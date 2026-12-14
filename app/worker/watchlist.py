"""Refresh manually selected catalog links from the supplied local fixture batch."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.collector.pipeline import record_listing
from app.database.history import append_price
from app.database.models import (
    MarketplaceRecord,
    ObservationRecord,
    OfferRecord,
    WatchedLink,
)
from app.marketplaces import FakeMarketplaceAdapter


def refresh_watched(
    session: Session, adapters: dict[str, FakeMarketplaceAdapter], now: datetime
) -> int:
    watched = set(session.scalars(select(WatchedLink.url)))
    if not watched:
        return 0
    count = 0
    for marketplace, adapter in adapters.items():
        if adapter.forced_status is not None or adapter.closed:
            continue
        for item in adapter.listings:
            if item.url not in watched:
                continue
            # A scenario in this batch may already have captured the same listing.
            observed = session.scalar(
                select(ObservationRecord.id)
                .join(OfferRecord, OfferRecord.id == ObservationRecord.offer_id)
                .where(
                    OfferRecord.marketplace_id == marketplace,
                    OfferRecord.source_id == item.source_id,
                    OfferRecord.seller_key == item.seller_key,
                    OfferRecord.variant_key == item.variant_key,
                    ObservationRecord.region == item.region,
                    ObservationRecord.observed_at == now,
                )
                .limit(1)
            )
            if observed is not None:
                continue
            if session.get(MarketplaceRecord, marketplace) is None:
                session.add(MarketplaceRecord(id=marketplace))
                session.flush()
            obs = record_listing(session, marketplace, item, now)
            if item.price_minor is not None:
                append_price(
                    session,
                    observation_id=obs.id,
                    offer_id=obs.offer_id,
                    price_minor=item.price_minor,
                    currency=item.currency,
                    condition=item.price_condition,
                    region=item.region,
                    observed_at=now,
                )
            count += 1
    return count
