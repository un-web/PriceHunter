"""Offline end-to-end catalog -> persistence -> candidate -> outbox tests."""

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select

from app.collector.normalize import NormalizedOffer, ParseStatus
from app.collector.pipeline import collect_scenario
from app.database import create_local_engine, session_factory
from app.database.models import (
    AnomalyRecord,
    NotificationOutboxRecord,
    ObservationRecord,
    PriceHistoryRecord,
)
from app.marketplaces import (
    AdapterError,
    AdapterStatus,
    FakeMarketplaceAdapter,
    PublicListing,
)
from app.notifications.dispatch import dispatch_confirmed
from app.scenarios import Marketplace, Scenario
from app.settings import AppSettings


@pytest.fixture
def factory(tmp_path: Path):
    path = tmp_path / "pipeline.sqlite3"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{path.as_posix()}")
    command.upgrade(config, "head")
    engine = create_local_engine(
        AppSettings(database_url=f"sqlite:///{path.as_posix()}")
    )
    try:
        yield session_factory(engine)
    finally:
        engine.dispose()


def scenario(method: str = "manual_threshold") -> Scenario:
    return Scenario.model_validate(
        {
            "name": "SSD",
            "marketplaces": ["ozon"],
            "search": {"mode": "query", "value": "SSD"},
            "anomaly": {
                "methods": [method],
                "target_price_minor": 500000 if method == "manual_threshold" else None,
            },
            "region": "Москва",
        }
    )


def listing(price: int | None, region: str = "Москва") -> PublicListing:
    return PublicListing(
        source_id="ssd-123",
        url="https://example.test/ssd-123",
        title="SSD NVMe 2TB",
        price_minor=price,
        currency="RUB",
        seller_key="seller",
        variant_key="2TB",
        region=region,
        provenance={"fixture": "true"},
    )


def collect(
    factory, settings: Scenario, adapter: FakeMarketplaceAdapter, now: datetime
):
    with factory.begin() as session:
        return asyncio.run(collect_scenario(session, settings, adapter, now=now))


def count(factory, model) -> int:
    with factory() as session:
        return session.scalar(select(func.count()).select_from(model))


def test_full_pipeline_and_repeat_is_idempotent(factory) -> None:
    now = datetime(2026, 12, 12, tzinfo=timezone.utc)
    adapter = FakeMarketplaceAdapter(listings=(listing(400000),))
    first = collect(factory, scenario(), adapter, now)
    assert first.status == AdapterStatus.OK
    assert (first.observations, first.candidates, first.queued) == (1, 1, 2)
    assert count(factory, ObservationRecord) == 1
    assert count(factory, PriceHistoryRecord) == 1
    assert count(factory, AnomalyRecord) == 1
    assert count(factory, NotificationOutboxRecord) == 2

    second = collect(factory, scenario(), adapter, now + timedelta(hours=1))
    assert (second.observations, second.candidates, second.queued) == (1, 0, 0)
    assert count(factory, PriceHistoryRecord) == 2
    assert count(factory, AnomalyRecord) == 1
    with factory() as session:
        anomaly = session.scalar(select(AnomalyRecord))
        assert anomaly.verification_status == "unverified"


def test_no_candidate_for_cold_start_or_missing_price(factory) -> None:
    now = datetime(2026, 12, 12, tzinfo=timezone.utc)
    result = collect(
        factory,
        scenario("historical_median"),
        FakeMarketplaceAdapter(listings=(listing(400000),)),
        now,
    )
    assert result.candidates == result.queued == 0
    assert count(factory, PriceHistoryRecord) == 1
    missing = collect(
        factory,
        scenario(),
        FakeMarketplaceAdapter(listings=(listing(None),)),
        now + timedelta(minutes=5),
    )
    assert missing.candidates == 0
    assert count(factory, PriceHistoryRecord) == 1


@pytest.mark.parametrize(
    "status", [AdapterStatus.CAPTCHA, AdapterStatus.ACCESS_RESTRICTED]
)
def test_blocked_adapter_never_creates_alert(factory, status: AdapterStatus) -> None:
    result = collect(
        factory,
        scenario(),
        FakeMarketplaceAdapter(forced_status=status),
        datetime(2026, 12, 12, tzinfo=timezone.utc),
    )
    assert result.status == status
    assert result.observations == result.queued == 0
    assert count(factory, NotificationOutboxRecord) == 0


def test_region_mismatch_is_not_comparable(factory) -> None:
    result = collect(
        factory,
        scenario(),
        FakeMarketplaceAdapter(listings=(listing(300000, region="Казань"),)),
        datetime(2026, 12, 12, tzinfo=timezone.utc),
    )
    assert result.observations == result.queued == 0


def test_pagination_is_bounded(factory) -> None:
    adapter = FakeMarketplaceAdapter(
        listings=tuple(
            PublicListing(
                source_id=f"ssd-{i}",
                title=f"SSD {i}",
                url=f"https://example.test/{i}",
                currency="RUB",
                price_minor=400000,
                region="Москва",
            )
            for i in range(6)
        ),
        page_size=2,
    )
    with factory.begin() as session:
        result = asyncio.run(
            collect_scenario(
                session,
                scenario(),
                adapter,
                now=datetime(2026, 12, 12, tzinfo=timezone.utc),
                max_pages=1,
            )
        )
    assert result.pages == 1
    assert result.observations == 2


@pytest.mark.parametrize(
    ("origin", "price", "age_seconds", "expected"),
    [
        ("public_detail", 400000, 1, "confirmed"),
        ("public_listing", 400000, 1, "unverified"),
        ("public_detail", 400001, 1, "unverified"),
        ("public_detail", 400000, -1, "unverified"),
    ],
)
def test_candidate_confirmation_controls_dispatch(
    factory, origin, price, age_seconds, expected
):
    now = datetime(2026, 12, 12, tzinfo=timezone.utc)
    adapter = FakeMarketplaceAdapter(listings=(listing(400000),))

    async def read_detail(item):
        return NormalizedOffer(
            marketplace=Marketplace.OZON,
            source_id=item.source_id,
            url=item.url,
            title=item.title,
            price_minor=price,
            currency=item.currency,
            seller_key=item.seller_key,
            variant_key=item.variant_key,
            region=item.region,
            price_condition=item.price_condition,
            observed_at=now + timedelta(seconds=age_seconds),
            parse_status=ParseStatus.OK,
            provenance={"source": origin},
        )

    collect(factory, scenario(), adapter, now - timedelta(hours=1))
    with factory.begin() as session:
        summary = asyncio.run(
            collect_scenario(
                session, scenario(), adapter, now=now, read_detail=read_detail
            )
        )
    assert summary.queued == 0
    assert count(factory, NotificationOutboxRecord) == 2
    with factory() as session:
        anomaly = session.scalar(select(AnomalyRecord))
        assert anomaly.verification_status == expected
        if expected == "confirmed":
            assert anomaly.evidence["detail"]["price_minor"] == 400000
    dispatch = asyncio.run(dispatch_confirmed(factory, now=now))
    assert dispatch.eligible == (2 if expected == "confirmed" else 0)


def test_detail_access_block_stops_collection(factory):
    adapter = FakeMarketplaceAdapter(listings=(listing(400000),))

    async def blocked(item):
        raise AdapterError(AdapterStatus.CAPTCHA, "fixture challenge")

    with factory.begin() as session:
        result = asyncio.run(
            collect_scenario(
                session,
                scenario(),
                adapter,
                now=datetime(2026, 12, 12, tzinfo=timezone.utc),
                read_detail=blocked,
            )
        )
    assert result.status == AdapterStatus.CAPTCHA
    assert result.queued == 0
