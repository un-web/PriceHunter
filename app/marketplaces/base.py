"""Protocol and evidence-rich result types for public marketplace adapters."""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

from app.scenarios import Marketplace, PriceFilters, SearchSpec


class AdapterStatus(StrEnum):
    OK = "ok"
    EMPTY = "empty"
    UNSUPPORTED = "unsupported"
    ACCESS_RESTRICTED = "access_restricted"
    CAPTCHA = "captcha"
    PARSE_ERROR = "parse_error"
    TIMEOUT = "timeout"
    LIMIT_REACHED = "limit_reached"


class AdapterError(Exception):
    """Explicit and structured failure; callers must not infer empty catalogs."""

    def __init__(self, status: AdapterStatus, message: str) -> None:
        self.status = status
        super().__init__(message)


@dataclass(frozen=True)
class AdapterCapabilities:
    """A site must declare its actually available public operations."""

    marketplace: Marketplace
    search: bool
    category: bool
    sorting: frozenset[str] = frozenset()
    filters: frozenset[str] = frozenset()
    detail_verification: bool = False


@dataclass(frozen=True)
class PublicListing:
    """Parsed public offer. Never imply this is the final checkout price."""

    source_id: str
    url: str
    title: str
    price_minor: int | None
    currency: str
    seller_key: str = ""
    variant_key: str = ""
    region: str | None = None
    price_condition: str = "public_listing"
    provenance: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.price_minor is not None and self.price_minor < 0:
            raise ValueError("price_minor must be nonnegative")


@dataclass(frozen=True)
class CatalogPage:
    status: AdapterStatus
    items: tuple[PublicListing, ...] = ()
    next_cursor: str | None = None
    reason: str | None = None

    def __post_init__(self) -> None:
        if self.status != AdapterStatus.OK and self.items:
            raise ValueError("non-OK results cannot contain listing items")


class MarketplaceAdapter(Protocol):
    @property
    def capabilities(self) -> AdapterCapabilities: ...

    async def browse(
        self,
        *,
        search: SearchSpec,
        filters: PriceFilters,
        cursor: str | None = None,
    ) -> CatalogPage: ...

    async def verify_public_detail(
        self, listing: PublicListing
    ) -> PublicListing | None: ...

    async def close(self) -> None: ...
