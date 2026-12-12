"""Durable outbox tests with real temporary SQLite and no network."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from app.database import create_local_engine, session_factory
from app.database.models import (
    AnomalyRecord,
    MarketplaceRecord,
    ObservationRecord,
    OfferRecord,
)
from app.notifications import (
    claim_due,
    enqueue,
    mark_delivered,
    mark_retry,
    recover_inflight,
)
from app.settings import AppSettings


@pytest.fixture
def store(tmp_path: Path):
    path = tmp_path / "outbox.sqlite3"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{path.as_posix()}")
    command.upgrade(config, "head")
    engine = create_local_engine(
        AppSettings(database_url=f"sqlite:///{path.as_posix()}")
    )
    factory = session_factory(engine)
    with factory.begin() as session:
        session.add(MarketplaceRecord(id="ozon"))
        offer = OfferRecord(
            marketplace_id="ozon",
            source_id="123",
            seller_key="seller",
            variant_key="ssd",
            url="https://example.test/123",
        )
        session.add(offer)
        session.flush()
        observation = ObservationRecord(
            offer_id=offer.id,
            source_url=offer.url,
            parse_status="ok",
        )
        session.add(observation)
        session.flush()
        anomaly = AnomalyRecord(
            observation_id=observation.id,
            method="manual_threshold",
            deviation_percent="40",
        )
        session.add(anomaly)
        session.flush()
        anomaly_id = anomaly.id
    try:
        yield factory, anomaly_id
    finally:
        engine.dispose()


def test_independent_channels_and_idempotency(store) -> None:
    factory, anomaly_id = store
    now = datetime.now(timezone.utc)
    with factory.begin() as session:
        telegram = enqueue(
            session,
            anomaly_id=anomaly_id,
            channel="telegram",
            idempotency_key="a:price1",
        )
        identical = enqueue(
            session,
            anomaly_id=anomaly_id,
            channel="telegram",
            idempotency_key="a:price1",
        )
        email = enqueue(
            session,
            anomaly_id=anomaly_id,
            channel="email",
            idempotency_key="a:price1",
        )
        assert telegram.id == identical.id
        assert email.id != telegram.id
    with factory.begin() as session:
        due = claim_due(session, now=now)
        assert len(due) == 2
        mark_delivered(
            session,
            next(row for row in due if row.channel == "email"),
            now=now,
        )
        mark_retry(
            session,
            next(row for row in due if row.channel == "telegram"),
            now=now,
            error_code="TEMPORARY_FAILURE",
        )
    with factory.begin() as session:
        assert not claim_due(session, now=now + timedelta(seconds=1))
        due = claim_due(session, now=now + timedelta(seconds=31))
        assert len(due) == 1
        assert due[0].channel == "telegram"


def test_recover_inflight(store) -> None:
    factory, anomaly_id = store
    now = datetime.now(timezone.utc)
    with factory.begin() as session:
        enqueue(
            session,
            anomaly_id=anomaly_id,
            channel="email",
            idempotency_key="second-price",
        )
    with factory.begin() as session:
        assert len(claim_due(session, now=now)) == 1
    with factory.begin() as session:
        assert recover_inflight(session) == 1
        assert len(claim_due(session, now=now)) == 1


def test_rejects_bad_channels(store) -> None:
    factory, anomaly_id = store
    with factory.begin() as session:
        with pytest.raises(ValueError, match="unsupported"):
            enqueue(
                session,
                anomaly_id=anomaly_id,
                channel="sms",
                idempotency_key="bad",
            )
