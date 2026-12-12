"""Deterministic SQLite scheduler tests, without a live clock or websites."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select

from app.database import create_local_engine, session_factory
from app.database.models import JobRecord, MarketplaceRecord, RunRecord, ScenarioRecord
from app.scheduler import (
    claim_due,
    complete_job,
    ensure_job,
    fail_job,
    pause_job,
    recover_expired,
    resume_job,
)
from app.settings import AppSettings


@pytest.fixture
def store(tmp_path: Path):
    path = tmp_path / "scheduler.sqlite3"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{path.as_posix()}")
    command.upgrade(config, "head")
    engine = create_local_engine(
        AppSettings(database_url=f"sqlite:///{path.as_posix()}")
    )
    factory = session_factory(engine)
    with factory.begin() as session:
        session.add(MarketplaceRecord(id="ozon"))
        scenario = ScenarioRecord(name="SSD", config={}, enabled=True)
        session.add(scenario)
        session.flush()
        scenario_id = scenario.id
    try:
        yield factory, scenario_id
    finally:
        engine.dispose()


def test_single_job_and_recurring_run_history(store) -> None:
    factory, scenario_id = store
    now = datetime(2026, 12, 12, tzinfo=timezone.utc)
    with factory.begin() as session:
        first = ensure_job(
            session,
            scenario_id=scenario_id,
            marketplace_id="ozon",
            due_at=now,
        )
        again = ensure_job(
            session,
            scenario_id=scenario_id,
            marketplace_id="ozon",
            due_at=now,
        )
        assert first.id == again.id
    with factory.begin() as session:
        due = claim_due(session, now=now)
        assert len(due) == 1
        assert not claim_due(session, now=now)
        complete_job(session, due[0], now=now, interval_minutes=60)
    with factory.begin() as session:
        assert not claim_due(session, now=now + timedelta(minutes=59))
        assert len(claim_due(session, now=now + timedelta(minutes=60))) == 1
    with factory() as session:
        runs = list(session.scalars(select(RunRecord)))
        assert [row.status for row in runs] == ["COMPLETED", "RUNNING"]


def test_recover_expired_job(store) -> None:
    factory, scenario_id = store
    now = datetime(2026, 12, 12, tzinfo=timezone.utc)
    with factory.begin() as session:
        ensure_job(session, scenario_id=scenario_id, marketplace_id="ozon", due_at=now)
    with factory.begin() as session:
        assert len(claim_due(session, now=now, lease_seconds=60)) == 1
    with factory.begin() as session:
        assert recover_expired(session, now=now + timedelta(seconds=61)) == 1
        assert len(claim_due(session, now=now + timedelta(seconds=61))) == 1


def test_failure_pauses_and_resume(store) -> None:
    factory, scenario_id = store
    now = datetime(2026, 12, 12, tzinfo=timezone.utc)
    with factory.begin() as session:
        ensure_job(session, scenario_id=scenario_id, marketplace_id="ozon", due_at=now)
    with factory.begin() as session:
        job = claim_due(session, now=now)[0]
        fail_job(session, job, now=now, retryable=False)
    with factory.begin() as session:
        assert not claim_due(session, now=now + timedelta(hours=5))
        attached = session.get(JobRecord, job.id)
        pause_job(session, attached)
        resume_job(session, attached, due_at=now)
        assert len(claim_due(session, now=now)) == 1


def test_invalid_schedule_bound(store) -> None:
    factory, scenario_id = store
    now = datetime(2026, 12, 12, tzinfo=timezone.utc)
    with factory.begin() as session:
        with pytest.raises(ValueError):
            ensure_job(
                session,
                scenario_id=scenario_id,
                marketplace_id="ozon",
                due_at=now,
                priority=100,
            )
