"""One-shot offline worker integration tests with temporary SQLite."""

import asyncio
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select

from app.database import create_local_engine, session_factory
from app.database.models import (
    JobRecord,
    NotificationOutboxRecord,
    RunRecord,
    ScenarioRecord,
)
from app.marketplaces import AdapterStatus, FakeMarketplaceAdapter, PublicListing
from app.scenarios import Scenario
from app.settings import AppSettings
from app.worker import run_once


@pytest.fixture
def store(tmp_path: Path):
    path = tmp_path / "worker.sqlite3"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{path.as_posix()}")
    command.upgrade(config, "head")
    engine = create_local_engine(
        AppSettings(database_url=f"sqlite:///{path.as_posix()}")
    )
    factory = session_factory(engine)
    try:
        yield factory
    finally:
        engine.dispose()


def scenario(enabled: bool = True) -> Scenario:
    return Scenario.model_validate(
        {
            "name": "SSD",
            "enabled": enabled,
            "marketplaces": ["ozon"],
            "search": {"mode": "query", "value": "SSD"},
            "anomaly": {
                "methods": ["manual_threshold"],
                "target_price_minor": 500000,
            },
        }
    )


def fake(status: AdapterStatus | None = None) -> dict[str, FakeMarketplaceAdapter]:
    return {
        "ozon": FakeMarketplaceAdapter(
            listings=(
                PublicListing(
                    source_id="ssd-1",
                    title="SSD NVMe",
                    url="https://example.test/ssd-1",
                    currency="RUB",
                    price_minor=400000,
                ),
            ),
            forced_status=status,
        )
    }


def run(factory, adapters, now):
    return asyncio.run(run_once(factory, adapters, now=now))


def count(factory, model) -> int:
    with factory() as session:
        return session.scalar(select(func.count()).select_from(model))


def test_success_durable_schedule_and_no_duplicate_alerts(store) -> None:
    now = datetime(2026, 12, 12, tzinfo=timezone.utc)
    with store.begin() as session:
        s = scenario()
        session.add(
            ScenarioRecord(name=s.name, enabled=True, config=s.model_dump(mode="json"))
        )
    first = run(store, fake(), now)
    assert (first.registered, first.completed, first.queued) == (1, 1, 2)
    assert count(store, NotificationOutboxRecord) == 2
    assert count(store, RunRecord) == 1
    before_due = run(store, fake(), now + timedelta(minutes=5))
    assert before_due.claimed == 0
    after_due = run(store, fake(), now + timedelta(hours=6))
    assert after_due.completed == 1
    assert after_due.queued == 0
    assert count(store, RunRecord) == 2
    assert count(store, NotificationOutboxRecord) == 2


def test_access_block_pauses_without_notification(store) -> None:
    now = datetime(2026, 12, 12, tzinfo=timezone.utc)
    with store.begin() as session:
        s = scenario()
        session.add(
            ScenarioRecord(name=s.name, enabled=True, config=s.model_dump(mode="json"))
        )
    result = run(store, fake(AdapterStatus.CAPTCHA), now)
    assert (result.paused, result.queued) == (1, 0)
    with store() as session:
        job = session.scalar(select(JobRecord))
        assert job.status == "PAUSED"
        assert session.scalar(select(RunRecord)).status == "FAILED"


def test_disabled_and_unsupported_are_not_scheduled(store) -> None:
    with store.begin() as session:
        s = scenario(enabled=False)
        session.add(
            ScenarioRecord(name=s.name, enabled=False, config=s.model_dump(mode="json"))
        )
    now = datetime(2026, 12, 12, tzinfo=timezone.utc)
    assert run(store, fake(), now).claimed == 0
    assert count(store, JobRecord) == 0
    assert run(store, {}, now).claimed == 0


def test_recover_expired_lease(store) -> None:
    from app.scheduler import claim_due, ensure_job

    now = datetime(2026, 12, 12, tzinfo=timezone.utc)
    with store.begin() as session:
        s = scenario()
        row = ScenarioRecord(
            name=s.name, enabled=True, config=s.model_dump(mode="json")
        )
        session.add(row)
        session.flush()
        from app.database.models import MarketplaceRecord

        session.add(MarketplaceRecord(id="ozon"))
        session.flush()
        ensure_job(session, scenario_id=row.id, marketplace_id="ozon", due_at=now)
    with store.begin() as session:
        assert len(claim_due(session, now=now, lease_seconds=60)) == 1
    result = run(store, fake(), now + timedelta(seconds=61))
    assert result.recovered == 1
    assert result.completed == 1
    with store() as session:
        assert [x.status for x in session.scalars(select(RunRecord))] == [
            "INTERRUPTED",
            "COMPLETED",
        ]


def test_ozon_fixture_worker_cli(store, tmp_path, monkeypatch):
    s = scenario()
    with store.begin() as session:
        session.add(
            ScenarioRecord(name=s.name, enabled=True, config=s.model_dump(mode="json"))
        )
    monkeypatch.setenv(
        "PRICEHUNTER_DATABASE_URL", f"sqlite:///{tmp_path / 'worker.sqlite3'}"
    )
    fixture = (
        Path(__file__).resolve().parents[1] / "config" / "ozon-catalog.example.json"
    )
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.worker.cli",
            "--once",
            "--ozon-fixtures",
            str(fixture),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=15,
    )
    summary = json.loads(result.stdout)
    assert (summary["completed"], summary["observations"], summary["queued"]) == (
        1,
        1,
        2,
    )
