"""Offline offer verification tests with independent fixture observations."""

from dataclasses import replace
from datetime import datetime, timezone

from app.collector.normalize import NormalizedOffer, ParseStatus
from app.collector.verify import VerificationStatus, verify_offer
from app.scenarios import Marketplace


def offer() -> NormalizedOffer:
    return NormalizedOffer(
        marketplace=Marketplace.OZON,
        source_id="product-123",
        url="https://example.test/123",
        title="SSD NVMe 2TB",
        price_minor=590000,
        currency="RUB",
        seller_key="seller",
        variant_key="2TB",
        region="Москва",
        price_condition="public_listing",
        observed_at=datetime(2026, 12, 12, tzinfo=timezone.utc),
        parse_status=ParseStatus.OK,
        provenance={"source": "fixture"},
    )


def test_confirm_exact_detail() -> None:
    listing = offer()
    result = verify_offer(listing, replace(listing))
    assert result.status == VerificationStatus.CONFIRMED
    assert result.confirmed_price_minor == 590000


def test_missing_detail_remains_unverified() -> None:
    assert verify_offer(offer(), None).status == VerificationStatus.UNVERIFIED


def test_variant_and_seller_mismatch_rejected() -> None:
    listing = offer()
    result = verify_offer(
        listing,
        replace(listing, variant_key="1TB", seller_key="other"),
    )
    assert result.status == VerificationStatus.REJECTED
    assert "variant_mismatch" in result.reasons
    assert "seller_mismatch" in result.reasons


def test_payment_and_region_differences_not_comparable() -> None:
    listing = offer()
    result = verify_offer(
        listing,
        replace(listing, price_condition="special_card", region="Казань"),
    )
    assert result.status == VerificationStatus.REJECTED
    assert "payment_mismatch" in result.reasons
    assert "region_mismatch" in result.reasons


def test_changed_price_not_claimed_confirmed() -> None:
    listing = offer()
    result = verify_offer(listing, replace(listing, price_minor=599000))
    assert result.status == VerificationStatus.UNVERIFIED
    assert "price_changed_since_listing" in result.reasons


def test_unreadable_detail_price_not_confirmed() -> None:
    listing = offer()
    result = verify_offer(
        listing,
        replace(listing, price_minor=None, parse_status=ParseStatus.MISSING_PRICE),
    )
    assert result.status == VerificationStatus.UNVERIFIED
