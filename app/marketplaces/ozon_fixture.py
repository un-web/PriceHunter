"""Ozon catalog contract exercised against local synthetic page snapshots."""

from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from app.collector.normalize import ParseStatus, RawCatalogListing, normalize_listing
from app.marketplaces.base import (
    AdapterCapabilities,
    AdapterStatus,
    CatalogPage,
    PublicListing,
)
from app.scenarios import Marketplace, PriceFilters, SearchSpec
from app.scenarios.models import SearchMode


class _FixtureModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class _Listing(_FixtureModel):
    source_id: str
    url: str
    title: str
    price_text: str | None = None
    seller_key: str = ""
    variant_key: str = ""
    region: str | None = None
    price_condition: str = "public_listing"


class _Page(_FixtureModel):
    status: AdapterStatus
    items: list[object] = Field(default_factory=list, max_length=500)

    @model_validator(mode="after")
    def check_items(self) -> "_Page":
        if bool(self.items) != (self.status == AdapterStatus.OK):
            raise ValueError("only a successful fixture page must contain items")
        return self


class _Catalog(_FixtureModel):
    mode: SearchMode
    value: str = Field(min_length=1)
    sort: Literal["relevance", "price_ascending"] = "relevance"
    pages: list[_Page] = Field(min_length=1, max_length=50)


_Catalogs = TypeAdapter(Annotated[list[_Catalog], Field(min_length=1, max_length=100)])


@dataclass
class OzonFixtureAdapter:
    """Replay pages for explicitly supplied mode, value and sort combinations."""

    _catalogs: dict[tuple[SearchMode, str, str], list[_Page]]
    _closed: bool = False

    @classmethod
    def from_json(cls, content: str) -> "OzonFixtureAdapter":
        fixtures = _Catalogs.validate_json(content)
        catalogs = {
            (entry.mode, entry.value, entry.sort): entry.pages for entry in fixtures
        }
        if len(catalogs) != len(fixtures):
            raise ValueError("duplicate Ozon fixture catalog")
        return cls(catalogs)

    @property
    def capabilities(self) -> AdapterCapabilities:
        return AdapterCapabilities(
            marketplace=Marketplace.OZON,
            search=True,
            category=True,
            sorting=frozenset(key[2] for key in self._catalogs),
            filters=frozenset({"price_min_minor", "price_max_minor", "exclude_words"}),
        )

    async def browse(
        self, *, search: SearchSpec, filters: PriceFilters, cursor: str | None = None
    ) -> CatalogPage:
        if self._closed:
            raise RuntimeError("adapter is closed")
        if (
            filters.currency != "RUB"
            or filters.brands
            or filters.rating_min is not None
            or filters.reviews_min is not None
            or filters.attributes
        ):
            return CatalogPage(
                AdapterStatus.UNSUPPORTED, reason="fixture filter unsupported"
            )
        pages = self._catalogs.get((search.mode, search.value, search.sort))
        if pages is None:
            return CatalogPage(AdapterStatus.UNSUPPORTED, reason="no matching fixture")
        start, remaining = 0, search.max_items
        if cursor is not None:
            try:
                start, remaining = map(int, cursor.split(":"))
                if not 0 < start < len(pages) or not 0 < remaining <= search.max_items:
                    raise ValueError
            except ValueError:
                return CatalogPage(
                    AdapterStatus.PARSE_ERROR, reason="invalid fixture cursor"
                )

        page = pages[start]
        if page.status != AdapterStatus.OK:
            return CatalogPage(page.status, reason="fixture page status")
        try:
            parsed = tuple(_parse_listing(item, start + 1) for item in page.items)
        except ValueError:
            return CatalogPage(
                AdapterStatus.PARSE_ERROR, reason="invalid fixture listing"
            )
        items = tuple(item for item in parsed if _matches(item, filters))[:remaining]
        remaining -= len(items)
        if remaining and start + 1 < len(pages):
            return CatalogPage(AdapterStatus.OK, items, f"{start + 1}:{remaining}")
        if items:
            return CatalogPage(AdapterStatus.OK, items)
        return CatalogPage(AdapterStatus.EMPTY)

    async def verify_public_detail(
        self, listing: PublicListing
    ) -> PublicListing | None:
        return None

    async def close(self) -> None:
        self._closed = True


def _parse_listing(value: object, page: int) -> PublicListing:
    item = _Listing.model_validate(value)
    offer = normalize_listing(
        RawCatalogListing(
            marketplace=Marketplace.OZON,
            **item.model_dump(),
            provenance={"origin": "synthetic_ozon_fixture", "fixture_page": str(page)},
        )
    )
    if offer.parse_status == ParseStatus.INVALID_PRICE or offer.currency not in (
        None,
        "RUB",
    ):
        raise ValueError("invalid fixture price")
    return PublicListing(
        source_id=offer.source_id,
        url=offer.url,
        title=offer.title,
        price_minor=offer.price_minor,
        currency="RUB",
        seller_key=offer.seller_key,
        variant_key=offer.variant_key,
        region=offer.region,
        price_condition=offer.price_condition,
        provenance=offer.provenance,
    )


def _matches(item: PublicListing, filters: PriceFilters) -> bool:
    if any(word.casefold() in item.title.casefold() for word in filters.exclude_words):
        return False
    return item.price_minor is None or (
        (filters.price_min_minor is None or item.price_minor >= filters.price_min_minor)
        and (
            filters.price_max_minor is None
            or item.price_minor <= filters.price_max_minor
        )
    )
