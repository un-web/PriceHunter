"""Offline normalization tests for catalog prices and variants."""

from datetime import datetime, timezone

import pytest

from app.collector import RawCatalogListing, normalize_listing
from app.collector.normalize import ParseStatus
from app.scenarios import Marketplace


def raw(price: str | None, variant: str = "2TB") -> RawCatalogListing:
    return RawCatalogListing(
        marketplace=Marketplace.OZON,
        source_id="123",
        url="https://example.test/123",
        title="SSD NVMe 2TB",
        price_text=price,
        seller_key="seller",
        variant_key=variant,
        region="Москва",
        price_condition="public_listing",
        observed_at=datetime(2026, 12, 12, tzinfo=timezone.utc),
        provenance={"selector": ".price"},
    )


@pytest.mark.parametrize(
    ("text", "minor", "currency"),
    [
        ("12 345,67 ₽", 1234567, "RUB"),
        ("999 ₽", 99900, "RUB"),
        ("1 234 RUB", 123400, "RUB"),
        ("19.95 USD", 1995, "USD"),
        ("€ 19.95", None, None),
    ],
)
def test_price_parsing(text: str, minor: int | None, currency: str | None) -> None:
    result = normalize_listing(raw(text))
    assert result.price_minor == minor
    assert result.currency == currency
    assert result.parse_status == (
        ParseStatus.OK if minor is not None else ParseStatus.INVALID_PRICE
    )


def test_missing_price_and_variant_provenance() -> None:
    one = normalize_listing(raw(None, "2TB"))
    two = normalize_listing(raw("8990 ₽", "1TB"))
    assert one.parse_status == ParseStatus.MISSING_PRICE
    assert one.price_minor is None
    assert one.variant_key != two.variant_key
    assert two.provenance == {"selector": ".price"}
    assert two.region == "Москва"


def test_rejects_bad_urls_and_naive_time() -> None:
    sample = raw("999 ₽")
    with pytest.raises(ValueError, match="URL"):
        normalize_listing(
            RawCatalogListing(
                marketplace=sample.marketplace,
                source_id=sample.source_id,
                url="file:///etc/passwd",
                title=sample.title,
                price_text=sample.price_text,
            )
        )
    with pytest.raises(ValueError, match="timezone"):
        normalize_listing(
            RawCatalogListing(
                marketplace=sample.marketplace,
                source_id=sample.source_id,
                url=sample.url,
                title=sample.title,
                price_text=sample.price_text,
                observed_at=datetime(2026, 12, 12),
            )
        )
