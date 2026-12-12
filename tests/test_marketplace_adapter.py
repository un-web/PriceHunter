"""Offline contract checks for marketplace adapter and fake."""

import asyncio

import pytest

from app.marketplaces import (
    AdapterStatus,
    CatalogPage,
    FakeMarketplaceAdapter,
    PublicListing,
)
from app.scenarios import PriceFilters, SearchSpec


def listing(
    source_id: str, price_minor: int | None, title: str = "SSD"
) -> PublicListing:
    return PublicListing(
        source_id=source_id,
        url=f"https://example.test/{source_id}",
        title=title,
        price_minor=price_minor,
        currency="RUB",
    )


def test_protocol_and_pagination() -> None:
    fake = FakeMarketplaceAdapter(
        listings=(listing("a", 900), listing("b", 100), listing("c", 500)),
    )
    assert hasattr(fake, "browse") and hasattr(fake, "capabilities")
    search = SearchSpec(mode="query", value="SSD", sort="price_ascending")
    filters = PriceFilters()
    first = asyncio.run(fake.browse(search=search, filters=filters))
    assert first.status == AdapterStatus.OK
    assert [x.source_id for x in first.items] == ["b", "c"]
    second = asyncio.run(
        fake.browse(search=search, filters=filters, cursor=first.next_cursor)
    )
    assert [x.source_id for x in second.items] == ["a"]
    assert second.next_cursor is None


def test_filters_and_empty_page() -> None:
    fake = FakeMarketplaceAdapter(
        listings=(listing("a", 900, "SSD 2TB"), listing("b", 100, "коробка SSD"))
    )
    result = asyncio.run(
        fake.browse(
            search=SearchSpec(mode="category", value="Storage"),
            filters=PriceFilters(price_min_minor=500, exclude_words=["коробка"]),
        )
    )
    assert [x.source_id for x in result.items] == ["a"]
    empty = asyncio.run(
        fake.browse(
            search=SearchSpec(mode="query", value="SSD"),
            filters=PriceFilters(price_min_minor=1000),
        )
    )
    assert empty.status == AdapterStatus.EMPTY


@pytest.mark.parametrize(
    "status",
    [AdapterStatus.CAPTCHA, AdapterStatus.ACCESS_RESTRICTED, AdapterStatus.PARSE_ERROR],
)
def test_failures_never_look_like_empty_catalog(status: AdapterStatus) -> None:
    fake = FakeMarketplaceAdapter(forced_status=status)
    result = asyncio.run(
        fake.browse(
            search=SearchSpec(mode="query", value="SSD"), filters=PriceFilters()
        )
    )
    assert result.status == status
    assert result.status != AdapterStatus.EMPTY


def test_unsupported_sort_and_closing() -> None:
    fake = FakeMarketplaceAdapter()
    result = asyncio.run(
        fake.browse(
            search=SearchSpec(mode="query", value="SSD", sort="rating"),
            filters=PriceFilters(),
        )
    )
    assert result.status == AdapterStatus.UNSUPPORTED
    asyncio.run(fake.close())
    with pytest.raises(RuntimeError, match="closed"):
        asyncio.run(
            fake.browse(
                search=SearchSpec(mode="query", value="SSD"), filters=PriceFilters()
            )
        )


def test_listing_invariants() -> None:
    with pytest.raises(ValueError, match="price_minor"):
        listing("a", -10)
    with pytest.raises(ValueError, match="non-OK"):
        CatalogPage(status=AdapterStatus.EMPTY, items=(listing("a", 1),))
