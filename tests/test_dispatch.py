"""Confirmed-only independent alert delivery tests with no real network."""

import asyncio
from datetime import datetime, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select

from app.database import create_local_engine, session_factory
from app.database.models import (
    AnomalyRecord,
    MarketplaceRecord,
    NotificationOutboxRecord,
    ObservationRecord,
    OfferRecord,
    PriceHistoryRecord,
)
from app.notifications import enqueue
from app.notifications.dispatch import dispatch_confirmed
from app.notifications.email import EmailDeliveryError
from app.notifications.telegram import TelegramDeliveryError
from app.settings import AppSettings


@pytest.fixture
def store(tmp_path: Path):
    path = tmp_path / "dispatch.sqlite3"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{path.as_posix()}")
    command.upgrade(config, "head")
    engine = create_local_engine(
        AppSettings(database_url=f"sqlite:///{path.as_posix()}")
    )
    factory = session_factory(engine)
    now = datetime(2026, 12, 12, tzinfo=timezone.utc)
    with factory.begin() as session:
        session.add(MarketplaceRecord(id="ozon"))
        offer = OfferRecord(
            marketplace_id="ozon",
            source_id="fixture-1",
            seller_key="seller",
            variant_key="2TB",
            url="https://example.test/ssd",
        )
        session.add(offer)
        session.flush()
        for verification in ("confirmed", "unverified"):
            obs = ObservationRecord(
                offer_id=offer.id,
                observed_at=now,
                source_url=offer.url,
                title="Test <script>",
                region="Москва",
                parse_status="ok",
            )
            session.add(obs)
            session.flush()
            session.add(
                PriceHistoryRecord(
                    offer_id=offer.id,
                    observation_id=obs.id,
                    observed_at=now,
                    price_minor=250000,
                    currency="RUB",
                    price_condition="public_listing",
                )
            )
            anomaly = AnomalyRecord(
                observation_id=obs.id,
                evidence={"folder": "Диски", "scenario_name": "8 ТБ"},
                method="manual_threshold",
                deviation_percent="40",
                verification_status=verification,
            )
            session.add(anomaly)
            session.flush()
            for channel in ("telegram", "email"):
                enqueue(
                    session,
                    anomaly_id=anomaly.id,
                    channel=channel,
                    idempotency_key=f"{verification}-event",
                )
    try:
        yield factory, now
    finally:
        engine.dispose()


class FakeTelegram:
    def __init__(self, fail: bool = False):
        self.messages = []
        self.fail = fail

    async def send(self, message: str) -> None:
        self.messages.append(message)
        if self.fail:
            raise TelegramDeliveryError("REMOTE_TEMPORARY_ERROR", True)


class FakeEmail:
    def __init__(self, fail: bool = False):
        self.messages = []
        self.fail = fail

    async def send(self, *, subject: str, text: str) -> None:
        self.messages.append((subject, text))
        if self.fail:
            raise EmailDeliveryError("AUTHENTICATION_FAILED", False)


def states(factory):
    with factory() as session:
        rows = list(
            session.scalars(
                select(NotificationOutboxRecord).order_by(NotificationOutboxRecord.id)
            )
        )
        return [(row.channel, row.status, row.attempts) for row in rows]


def test_preview_does_not_send_or_claim(store) -> None:
    factory, now = store
    telegram = FakeTelegram()
    summary = asyncio.run(dispatch_confirmed(factory, now=now, telegram=telegram))
    assert summary.dry_run
    assert summary.eligible == 1
    assert summary.claimed == 0
    assert not telegram.messages
    assert all(status == "pending" for _, status, _ in states(factory))


def test_confirmed_only_success_and_permanent_failure(store) -> None:
    factory, now = store
    telegram = FakeTelegram()
    email = FakeEmail(fail=True)
    summary = asyncio.run(
        dispatch_confirmed(
            factory,
            now=now,
            telegram=telegram,
            email=email,
            send_enabled=True,
        )
    )
    assert (summary.claimed, summary.delivered, summary.failed) == (2, 1, 1)
    assert len(telegram.messages) == 1
    assert "подтверждённая" in telegram.messages[0]
    assert "Папка: Диски" in telegram.messages[0]
    assert "Сценарий: 8 ТБ" in telegram.messages[0]
    assert len(email.messages) == 1
    assert email.messages[0][1] == telegram.messages[0]
    assert sorted(status for _, status, _ in states(factory)) == [
        "failed",
        "pending",
        "pending",
        "sent",
    ]


def test_temporary_error_remains_pending(store) -> None:
    factory, now = store
    summary = asyncio.run(
        dispatch_confirmed(
            factory,
            now=now,
            telegram=FakeTelegram(fail=True),
            send_enabled=True,
        )
    )
    assert summary.retried == 1
    with factory() as session:
        row = session.scalar(
            select(NotificationOutboxRecord).where(
                NotificationOutboxRecord.channel == "telegram",
                NotificationOutboxRecord.status == "pending",
                NotificationOutboxRecord.attempts == 1,
            )
        )
        assert row.next_attempt_at is not None


def test_send_without_transport_is_rejected(store) -> None:
    factory, now = store
    with pytest.raises(ValueError, match="transport"):
        asyncio.run(dispatch_confirmed(factory, now=now, send_enabled=True))
