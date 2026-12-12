"""Normalize public catalog observations without inventing missing prices."""

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from urllib.parse import urlsplit

from app.scenarios import Marketplace

_PRICE_PATTERN = re.compile(
    r"^\s*([0-9][0-9 \u00a0\u202f]*([.,][0-9]{1,2})?)\s*(₽|руб\.?|RUB|\$|USD|€|EUR|¥|CNY)\s*$",
    re.IGNORECASE,
)
_SYMBOL_CURRENCY = {
    "₽": "RUB",
    "РУБ": "RUB",
    "РУБ.": "RUB",
    "RUB": "RUB",
    "$": "USD",
    "USD": "USD",
    "€": "EUR",
    "EUR": "EUR",
    "¥": "CNY",
    "CNY": "CNY",
}


class ParseStatus(StrEnum):
    OK = "ok"
    MISSING_PRICE = "missing_price"
    INVALID_PRICE = "invalid_price"


@dataclass(frozen=True)
class RawCatalogListing:
    marketplace: Marketplace
    source_id: str
    url: str
    title: str
    price_text: str | None
    seller_key: str = ""
    variant_key: str = ""
    region: str | None = None
    price_condition: str = "public_listing"
    observed_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    provenance: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class NormalizedOffer:
    marketplace: Marketplace
    source_id: str
    url: str
    title: str
    price_minor: int | None
    currency: str | None
    seller_key: str
    variant_key: str
    region: str | None
    price_condition: str
    observed_at: datetime
    parse_status: ParseStatus
    provenance: dict[str, str]


def _parse_minor(value: str) -> tuple[int, str]:
    match = _PRICE_PATTERN.fullmatch(value)
    if match is None:
        raise ValueError("unrecognized public price")
    raw_amount = (
        match.group(1).replace(" ", "").replace("\u00a0", "").replace("\u202f", "")
    )
    currency = _SYMBOL_CURRENCY[match.group(3).upper()]
    amount_text = raw_amount.replace(",", ".")
    try:
        amount = Decimal(amount_text)
    except InvalidOperation as error:
        raise ValueError("invalid decimal amount") from error
    minor = amount * 100
    if not minor.is_finite() or minor < 0 or minor != minor.to_integral_value():
        raise ValueError("invalid amount precision")
    return int(minor), currency


def normalize_listing(raw: RawCatalogListing) -> NormalizedOffer:
    """Parse price with provenance, preserving lack of evidence explicitly."""
    url = urlsplit(raw.url)
    if url.scheme not in ("http", "https") or url.hostname is None:
        raise ValueError("listing must have a valid public web URL")
    if raw.observed_at.tzinfo is None:
        raise ValueError("observed_at must be timezone aware")
    if not raw.source_id.strip() or not raw.title.strip():
        raise ValueError("source_id and title are required")
    if raw.price_text is None or not raw.price_text.strip():
        status = ParseStatus.MISSING_PRICE
        minor = None
        currency = None
    else:
        try:
            minor, currency = _parse_minor(raw.price_text)
            status = ParseStatus.OK
        except ValueError:
            minor = None
            currency = None
            status = ParseStatus.INVALID_PRICE
    return NormalizedOffer(
        marketplace=raw.marketplace,
        source_id=raw.source_id,
        url=raw.url,
        title=raw.title,
        price_minor=minor,
        currency=currency,
        seller_key=raw.seller_key,
        variant_key=raw.variant_key,
        region=raw.region,
        price_condition=raw.price_condition,
        observed_at=raw.observed_at.astimezone(timezone.utc),
        parse_status=status,
        provenance=dict(raw.provenance),
    )
