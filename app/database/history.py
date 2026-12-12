"""Append-only offer price observations and comparable historical queries."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import PriceHistoryRecord


def append_price(
    session: Session,
    *,
    observation_id: int,
    offer_id: int,
    price_minor: int,
    currency: str,
    condition: str,
    observed_at: datetime,
    region: str | None,
    shipping_minor: int | None = None,
) -> PriceHistoryRecord:
    """Append once for a source observation, without overwriting prior prices."""
    if price_minor < 0 or (shipping_minor is not None and shipping_minor < 0):
        raise ValueError("prices must be nonnegative integer minor units")
    if observed_at.tzinfo is None:
        raise ValueError("observation timestamps must be timezone aware")
    if len(currency) != 3 or not currency.isupper():
        raise ValueError("currency must be an uppercase ISO code")
    old = session.scalar(
        select(PriceHistoryRecord).where(
            PriceHistoryRecord.observation_id == observation_id
        )
    )
    if old is not None:
        if old.offer_id != offer_id or old.price_minor != price_minor:
            raise ValueError("an observation cannot be rewritten with a new price")
        return old
    record = PriceHistoryRecord(
        observation_id=observation_id,
        offer_id=offer_id,
        price_minor=price_minor,
        shipping_minor=shipping_minor,
        currency=currency,
        price_condition=condition,
        region=region,
        observed_at=observed_at.astimezone(timezone.utc),
    )
    session.add(record)
    session.flush()
    return record


def price_window(
    session: Session,
    *,
    offer_id: int,
    currency: str,
    condition: str,
    region: str | None,
    start_at: datetime,
    end_at: datetime,
) -> list[PriceHistoryRecord]:
    """Get comparable observations only: same offer, region, currency, terms."""
    if start_at.tzinfo is None or end_at.tzinfo is None:
        raise ValueError("window timestamps must be timezone aware")
    if start_at >= end_at:
        raise ValueError("start_at must be earlier than end_at")
    statement = (
        select(PriceHistoryRecord)
        .where(
            PriceHistoryRecord.offer_id == offer_id,
            PriceHistoryRecord.currency == currency,
            PriceHistoryRecord.price_condition == condition,
            PriceHistoryRecord.region == region,
            PriceHistoryRecord.observed_at >= start_at.astimezone(timezone.utc),
            PriceHistoryRecord.observed_at < end_at.astimezone(timezone.utc),
        )
        .order_by(PriceHistoryRecord.observed_at)
    )
    return list(session.scalars(statement))


def recent_window(
    session: Session,
    *,
    offer_id: int,
    currency: str,
    condition: str,
    region: str | None,
    now: datetime,
    days: int = 30,
) -> list[PriceHistoryRecord]:
    if not 1 <= days <= 365:
        raise ValueError("days must be within 1..365")
    return price_window(
        session,
        offer_id=offer_id,
        currency=currency,
        condition=condition,
        region=region,
        start_at=now - timedelta(days=days),
        end_at=now,
    )
