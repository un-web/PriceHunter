"""Deterministic fake marketplace adapter; no browser or network calls."""

from dataclasses import dataclass, field

from app.marketplaces.base import (
    AdapterCapabilities,
    AdapterStatus,
    CatalogPage,
    PublicListing,
)
from app.scenarios import Marketplace, PriceFilters, SearchMode, SearchSpec


@dataclass
class FakeMarketplaceAdapter:
    """Fixture adapter for scenario contracts, pagination and explicit failures."""

    marketplace: Marketplace = Marketplace.OZON
    listings: tuple[PublicListing, ...] = field(default_factory=tuple)
    page_size: int = 2
    forced_status: AdapterStatus | None = None
    closed: bool = False

    @property
    def capabilities(self) -> AdapterCapabilities:
        return AdapterCapabilities(
            marketplace=self.marketplace,
            search=True,
            category=True,
            sorting=frozenset({"relevance", "price_ascending"}),
            filters=frozenset({"price_min_minor", "price_max_minor"}),
            detail_verification=True,
        )

    async def browse(
        self,
        *,
        search: SearchSpec,
        filters: PriceFilters,
        cursor: str | None = None,
    ) -> CatalogPage:
        if self.closed:
            raise RuntimeError("adapter is closed")
        if self.forced_status is not None:
            return CatalogPage(status=self.forced_status, reason="fixture override")
        if search.mode not in (SearchMode.QUERY, SearchMode.CATEGORY):
            return CatalogPage(status=AdapterStatus.UNSUPPORTED, reason="search mode")
        if search.sort not in self.capabilities.sorting:
            return CatalogPage(status=AdapterStatus.UNSUPPORTED, reason="sorting")
        if self.page_size <= 0:
            raise ValueError("page_size must be positive")
        try:
            offset = int(cursor) if cursor is not None else 0
        except ValueError:
            return CatalogPage(status=AdapterStatus.PARSE_ERROR, reason="cursor")
        if offset < 0:
            return CatalogPage(status=AdapterStatus.PARSE_ERROR, reason="cursor")

        def eligible(item: PublicListing) -> bool:
            if any(
                word.casefold() in item.title.casefold()
                for word in filters.exclude_words
            ):
                return False
            if item.price_minor is None:
                return True
            return (
                filters.price_min_minor is None
                or item.price_minor >= filters.price_min_minor
            ) and (
                filters.price_max_minor is None
                or item.price_minor <= filters.price_max_minor
            )

        matched = tuple(item for item in self.listings if eligible(item))[
            : search.max_items
        ]
        if search.sort == "price_ascending":
            matched = tuple(
                sorted(
                    matched,
                    key=lambda item: (
                        item.price_minor is None,
                        item.price_minor if item.price_minor is not None else 0,
                    ),
                )
            )
        page = matched[offset : offset + self.page_size]
        if not page:
            return CatalogPage(status=AdapterStatus.EMPTY)
        next_offset = offset + len(page)
        return CatalogPage(
            status=AdapterStatus.OK,
            items=page,
            next_cursor=str(next_offset) if next_offset < len(matched) else None,
        )

    async def verify_public_detail(
        self, listing: PublicListing
    ) -> PublicListing | None:
        return next(
            (item for item in self.listings if item.source_id == listing.source_id),
            None,
        )

    async def close(self) -> None:
        self.closed = True
