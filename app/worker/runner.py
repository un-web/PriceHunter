"""One-shot worker connecting persistent jobs to the fake catalog pipeline.

This worker is intentionally offline-only. Real marketplace adapters are
rejected until documented permission and a separate explicit opt-in exist.
"""

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.collector.pipeline import CollectionSummary, collect_scenario
from app.database.models import JobRecord, MarketplaceRecord, ScenarioRecord
from app.marketplaces import AdapterStatus, FakeMarketplaceAdapter
from app.scenarios import Scenario
from app.scheduler import (
    claim_due,
    complete_job,
    ensure_job,
    fail_job,
    recover_expired,
)
from app.worker.watchlist import refresh_watched

PRIORITIES = {"low": -1, "normal": 0, "high": 1}


@dataclass(frozen=True)
class WorkerResult:
    registered: int
    recovered: int
    claimed: int
    completed: int
    paused: int
    retried: int
    observations: int
    candidates: int
    queued: int


def _validate_adapters(adapters: dict[str, FakeMarketplaceAdapter]) -> None:
    for key, adapter in adapters.items():
        if type(adapter) is not FakeMarketplaceAdapter:
            raise ValueError("the local worker only supports the offline fake adapter")
        if key != adapter.capabilities.marketplace.value:
            raise ValueError("adapter key must match its marketplace")


def sync_jobs(
    session: Session,
    adapters: dict[str, FakeMarketplaceAdapter],
    *,
    now: datetime,
) -> int:
    """Register enabled scenario/marketplace pairs with an available fake adapter."""
    _validate_adapters(adapters)
    if now.tzinfo is None:
        raise ValueError("now must be timezone aware")
    now = now.astimezone(timezone.utc)
    registered = 0
    for row in session.scalars(select(ScenarioRecord).order_by(ScenarioRecord.id)):
        scenario = Scenario.model_validate(row.config)
        if not (row.enabled and scenario.enabled and scenario.schedule.enabled):
            continue
        for marketplace in scenario.marketplaces:
            if marketplace.value not in adapters:
                continue
            if session.get(MarketplaceRecord, marketplace.value) is None:
                session.add(MarketplaceRecord(id=marketplace.value))
                session.flush()
            existing = session.scalar(
                select(JobRecord).where(
                    JobRecord.scenario_id == row.id,
                    JobRecord.marketplace_id == marketplace.value,
                )
            )
            if existing is None:
                ensure_job(
                    session,
                    scenario_id=row.id,
                    marketplace_id=marketplace.value,
                    due_at=now,
                    priority=PRIORITIES[scenario.schedule.priority],
                )
                registered += 1
    return registered


async def run_once(
    factory: sessionmaker[Session],
    adapters: dict[str, FakeMarketplaceAdapter],
    *,
    now: datetime,
    max_jobs: int = 20,
    max_pages: int = 10,
) -> WorkerResult:
    """Process a bounded batch of due offline jobs; persist each result.

    Invoke explicitly, never at import time. External messages are not sent.
    """
    _validate_adapters(adapters)
    if now.tzinfo is None:
        raise ValueError("now must be timezone aware")
    if not 1 <= max_jobs <= 20 or not 1 <= max_pages <= 50:
        raise ValueError("invalid worker bounds")
    now = now.astimezone(timezone.utc)
    now = now.astimezone(timezone.utc)
    with factory.begin() as session:
        recovered = recover_expired(session, now=now)
        registered = sync_jobs(session, adapters, now=now)
    with factory.begin() as session:
        claimed = claim_due(session, now=now, limit=max_jobs)
        job_ids = [job.id for job in claimed]

    completed = paused = retried = observations = candidates = queued = 0
    for job_id in job_ids:
        with factory() as session:
            job = session.get(JobRecord, job_id)
            row = session.get(ScenarioRecord, job.scenario_id)
            adapter = adapters.get(job.marketplace_id)
            if row is None or adapter is None or not row.enabled:
                scenario = None
            else:
                scenario = Scenario.model_validate(row.config)

        result: CollectionSummary | None = None
        failed = False
        if scenario is not None and scenario.enabled and scenario.schedule.enabled:
            try:
                with factory.begin() as session:
                    result = await collect_scenario(
                        session,
                        scenario,
                        adapter,
                        now=now,
                        max_pages=max_pages,
                        scenario_id=job.scenario_id,
                    )
            except Exception:
                failed = True

        with factory.begin() as session:
            job = session.get(JobRecord, job_id)
            if (
                scenario is None
                or not scenario.enabled
                or not scenario.schedule.enabled
            ):
                fail_job(session, job, now=now, retryable=False)
                paused += 1
            elif failed or result is None:
                fail_job(session, job, now=now, retryable=True)
                if job.status == "PAUSED":
                    paused += 1
                else:
                    retried += 1
            elif result.status in (AdapterStatus.OK, AdapterStatus.LIMIT_REACHED):
                complete_job(
                    session,
                    job,
                    now=now,
                    interval_minutes=scenario.schedule.interval_minutes,
                )
                completed += 1
            else:
                retryable = result.status == AdapterStatus.TIMEOUT
                fail_job(session, job, now=now, retryable=retryable)
                if job.status == "PAUSED":
                    paused += 1
                else:
                    retried += 1
        if result is not None:
            observations += result.observations
            candidates += result.candidates
            queued += result.queued
    with factory.begin() as session:
        observations += refresh_watched(session, adapters, now)
    return WorkerResult(
        registered=registered,
        recovered=recovered,
        claimed=len(job_ids),
        completed=completed,
        paused=paused,
        retried=retried,
        observations=observations,
        candidates=candidates,
        queued=queued,
    )
