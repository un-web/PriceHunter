"""Conservative comparison of listing and independently supplied detail evidence.

No network request is performed here. The caller must obtain and label the
second observation using a site adapter that is permitted to access that page.
"""

from dataclasses import dataclass
from enum import StrEnum

from app.collector.normalize import NormalizedOffer, ParseStatus


class VerificationStatus(StrEnum):
    CONFIRMED = "confirmed"
    UNVERIFIED = "unverified"
    REJECTED = "rejected"


@dataclass(frozen=True)
class VerificationResult:
    status: VerificationStatus
    reasons: tuple[str, ...]
    confirmed_price_minor: int | None = None


def verify_offer(
    listing: NormalizedOffer, detail: NormalizedOffer | None
) -> VerificationResult:
    """Confirm only exact identity and comparable price conditions."""
    if detail is None:
        return VerificationResult(
            VerificationStatus.UNVERIFIED, ("detail_unavailable",)
        )
    checks = (
        (listing.marketplace == detail.marketplace, "marketplace_mismatch"),
        (listing.source_id == detail.source_id, "source_id_mismatch"),
        (listing.seller_key == detail.seller_key, "seller_mismatch"),
        (listing.variant_key == detail.variant_key, "variant_mismatch"),
        (listing.region == detail.region, "region_mismatch"),
        (listing.price_condition == detail.price_condition, "payment_mismatch"),
        (listing.currency == detail.currency, "currency_mismatch"),
    )
    reasons = tuple(reason for ok, reason in checks if not ok)
    if reasons:
        return VerificationResult(VerificationStatus.REJECTED, reasons)
    if not all(
        value and value.strip()
        for value in (
            listing.source_id,
            listing.seller_key,
            listing.variant_key,
            listing.region,
            listing.price_condition,
            listing.currency,
        )
    ):
        return VerificationResult(
            VerificationStatus.UNVERIFIED, ("identity_or_conditions_incomplete",)
        )
    if (
        listing.parse_status != ParseStatus.OK
        or detail.parse_status != ParseStatus.OK
        or detail.price_minor is None
        or listing.price_minor is None
    ):
        return VerificationResult(
            VerificationStatus.UNVERIFIED, ("price_not_readable",)
        )
    if detail.price_minor != listing.price_minor:
        return VerificationResult(
            VerificationStatus.UNVERIFIED,
            ("price_changed_since_listing",),
            confirmed_price_minor=detail.price_minor,
        )
    if listing.url.split("?")[0] != detail.url.split("?")[0]:
        return VerificationResult(
            VerificationStatus.UNVERIFIED, ("detail_url_changed",)
        )
    return VerificationResult(
        VerificationStatus.CONFIRMED,
        (),
        confirmed_price_minor=detail.price_minor,
    )
