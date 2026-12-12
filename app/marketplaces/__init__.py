"""Site adapter contracts and deterministic offline fake."""

from .base import (
    AdapterCapabilities,
    AdapterError,
    AdapterStatus,
    CatalogPage,
    MarketplaceAdapter,
    PublicListing,
)
from .fake import FakeMarketplaceAdapter

__all__ = [
    "AdapterCapabilities",
    "AdapterError",
    "AdapterStatus",
    "CatalogPage",
    "FakeMarketplaceAdapter",
    "MarketplaceAdapter",
    "PublicListing",
]
