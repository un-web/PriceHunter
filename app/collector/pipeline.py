"""Bounded offline-compatible monitor pipeline; never sends notifications.

The caller supplies a permitted adapter and an explicit transaction/session.
Only listing-level evidence is stored; anomalies remain unverified until
independent detail evidence exists. Notification records are queued, not sent.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics import AnomalyStatus, analyze_price
from app.database.history import append_price, price_window
from app.database.models import (
    AnomalyRecord,
    MarketplaceRecord,
    NotificationOutboxRecord,
    ObservationRecord,
    OfferRecord,
)
from app.marketplaces import AdapterStatus, MarketplaceAdapter, PublicListing
from app.notifications import enqueue
from app.scenarios import Scenario


@dataclass(frozen=True)
class CollectionSummary:
    status: AdapterStatus
    observations: int = 0
    candidates: int = 0
    queued: int = 0
    pages: int = 0
    reason: str | None = None


def record_listing(
    session: Session, marketplace_id: str, item: PublicListing, now: datetime
) -> ObservationRecord:
    """Store the catalog identity and observed context for a listing."""
    existing = session.scalar(
        select(OfferRecord).where(
            OfferRecord.marketplace_id == marketplace_id,
            OfferRecord.source_id == item.source_id,
            OfferRecord.seller_key == item.seller_key,
            OfferRecord.variant_key == item.variant_key,
        )
    )
    if existing is None:
        existing = OfferRecord(
            marketplace_id=marketplace_id,
            source_id=item.source_id,
            seller_key=item.seller_key,
            variant_key=item.variant_key,
            url=item.url,
        )
        session.add(existing)
        session.flush()
    obs = ObservationRecord(
        offer_id=existing.id,
        observed_at=now,
        title=item.title,
        source_url=item.url,
        region=item.region,
        parse_status="ok" if item.price_minor is not None else "missing_price",
        provenance={"source": "public_listing", **item.provenance},
    )
    session.add(obs)
    session.flush()
    return obs


async def collect_scenario(
    session: Session,
    scenario: Scenario,
    adapter: MarketplaceAdapter,
    *,
    now: datetime,
    max_pages: int = 10,
    scenario_id: int | None = None,
) -> CollectionSummary:
    """Collect and evaluate listings in one caller-owned database transaction.

    A test adapter may be used without network; the caller must explicitly
    authorize any real adapter. Do not retry CAPTCHA or access restrictions.
    """
    if now.tzinfo is None:
        raise ValueError("now must be timezone aware")
    if not 1 <= max_pages <= 50:
        raise ValueError("max_pages must be between 1 and 50")
    marketplace = adapter.capabilities.marketplace
    if marketplace not in scenario.marketplaces or not scenario.enabled:
        return CollectionSummary(
            AdapterStatus.UNSUPPORTED,
            reason="scenario disabled or marketplace mismatch",
        )
    if (scenario.search.mode.value == "query" and not adapter.capabilities.search) or (
        scenario.search.mode.value == "category" and not adapter.capabilities.category
    ):
        return CollectionSummary(
            AdapterStatus.UNSUPPORTED, reason="search capability unsupported"
        )
    if scenario.search.sort not in adapter.capabilities.sorting:
        return CollectionSummary(
            AdapterStatus.UNSUPPORTED, reason="sorting unsupported"
        )
    if session.get(MarketplaceRecord, marketplace.value) is None:
        session.add(MarketplaceRecord(id=marketplace.value))
        session.flush()

    observations = candidates = queued = pages = 0
    cursor = None
    seen_cursors: set[str] = set()
    seen_offers: set[tuple[str, str, str]] = set()
    now = now.astimezone(timezone.utc)
    for _ in range(max_pages):
        page = await adapter.browse(
            search=scenario.search, filters=scenario.filters, cursor=cursor
        )
        pages += 1
        if page.status == AdapterStatus.EMPTY:
            return CollectionSummary(
                AdapterStatus.OK, observations, candidates, queued, pages
            )
        if page.status != AdapterStatus.OK:
            return CollectionSummary(
                page.status, observations, candidates, queued, pages, page.reason
            )
        for item in page.items:
            key = (item.source_id, item.seller_key, item.variant_key)
            if key in seen_offers:
                continue
            seen_offers.add(key)
            if item.price_minor is not None and item.price_minor < 0:
                continue
            if (
                item.price_minor is not None
                and item.currency != scenario.filters.currency
            ):
                continue
            if any(
                word.casefold() in item.title.casefold()
                for word in scenario.filters.exclude_words
            ):
                continue
            if scenario.region is not None and item.region != scenario.region:
                continue
            obs = record_listing(session, marketplace.value, item, now)
            observations += 1
            if item.price_minor is None:
                continue
            # Query before appending the current observation: never include it in baseline.
            baseline = price_window(
                session,
                offer_id=obs.offer_id,
                currency=item.currency,
                condition=item.price_condition,
                region=item.region,
                start_at=now - timedelta(days=scenario.anomaly.history_days),
                end_at=now,
            )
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
            for method in sorted(scenario.anomaly.methods):
                decision = analyze_price(
                    method=method,
                    current_minor=item.price_minor,
                    target_price_minor=scenario.anomaly.target_price_minor,
                    threshold_percent=scenario.anomaly.threshold_percent,
                    reference_samples_minor=tuple(row.price_minor for row in baseline),
                )
                if decision.status != AnomalyStatus.CANDIDATE:
                    continue
                # One alert per offer, method and displayed price. In particular,
                # repeated scheduled checks must not spam the same price.
                idempotency_key = (
                    f"offer:{obs.offer_id}:method:{method}:minor:{item.price_minor}"
                )
                if scenario_id is not None:
                    idempotency_key = f"scenario:{scenario_id}:{idempotency_key}"
                prior = session.scalar(
                    select(NotificationOutboxRecord).where(
                        NotificationOutboxRecord.idempotency_key == idempotency_key
                    )
                )
                if prior is not None:
                    continue
                channels = tuple(
                    channel
                    for channel in ("telegram", "email")
                    if getattr(scenario.notifications, channel)
                )
                if (
                    not channels
                    and session.scalar(
                        select(AnomalyRecord.id)
                        .where(
                            AnomalyRecord.evidence["event_key"].as_string()
                            == idempotency_key
                        )
                        .limit(1)
                    )
                    is not None
                ):
                    continue
                anomaly = AnomalyRecord(
                    observation_id=obs.id,
                    method=method,
                    deviation_percent=str(decision.deviation_percent),
                    verification_status="unverified",
                    evidence={
                        "event_key": idempotency_key,
                        "scenario_id": scenario_id,
                        "scenario_name": scenario.name,
                        "folder": scenario.folder,
                        "reference_minor": str(decision.reference_minor),
                        "sample_count": decision.sample_count,
                        "source": "public_listing",
                        "region": item.region,
                        "condition": item.price_condition,
                    },
                )
                session.add(anomaly)
                session.flush()
                candidates += 1
                for channel in channels:
                    enqueue(
                        session,
                        anomaly_id=anomaly.id,
                        channel=channel,
                        idempotency_key=idempotency_key,
                    )
                    queued += 1
        if page.next_cursor is None:
            return CollectionSummary(
                AdapterStatus.OK, observations, candidates, queued, pages
            )
        if page.next_cursor in seen_cursors:
            return CollectionSummary(
                AdapterStatus.PARSE_ERROR,
                observations,
                candidates,
                queued,
                pages,
                "repeating pagination cursor",
            )
        seen_cursors.add(page.next_cursor)
        cursor = page.next_cursor
    return CollectionSummary(
        AdapterStatus.LIMIT_REACHED,
        observations,
        candidates,
        queued,
        pages,
        "max_pages reached",
    )
