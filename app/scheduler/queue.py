"""Database-backed, bounded scheduler operations for a local single worker.

Each scenario/marketplace has one reusable JobRecord. RunRecord is append-only.
The caller commits a claim transaction before executing an adapter and commits
the result in a new transaction. No marketplace requests are made here.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.database.models import JobRecord, RunRecord, ScenarioRecord


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("schedule timestamps must be timezone aware")
    return value.astimezone(timezone.utc)


def ensure_job(
    session: Session,
    *,
    scenario_id: int,
    marketplace_id: str,
    due_at: datetime,
    priority: int = 0,
) -> JobRecord:
    """Register a recurring job once; preserve its schedule on re-registration."""
    due_at = _utc(due_at)
    if not -10 <= priority <= 10:
        raise ValueError("priority out of range")
    existing = session.scalar(
        select(JobRecord).where(
            JobRecord.scenario_id == scenario_id,
            JobRecord.marketplace_id == marketplace_id,
        )
    )
    if existing is not None:
        return existing
    item = JobRecord(
        scenario_id=scenario_id,
        marketplace_id=marketplace_id,
        due_at=due_at,
        priority=priority,
        status="PENDING",
        attempts=0,
    )
    session.add(item)
    session.flush()
    return item


def claim_due(
    session: Session,
    *,
    now: datetime,
    limit: int = 1,
    lease_seconds: int = 180,
) -> list[JobRecord]:
    """Claim due jobs in priority/time order, with a bounded execution lease."""
    now = _utc(now)
    if not 1 <= limit <= 20 or not 1 <= lease_seconds <= 3600:
        raise ValueError("invalid batch or lease limit")
    ids = list(
        session.scalars(
            select(JobRecord.id)
            .join(ScenarioRecord)
            .where(
                ScenarioRecord.enabled.is_(True),
                JobRecord.status == "PENDING",
                JobRecord.due_at <= now,
            )
            .order_by(
                JobRecord.priority.desc(),
                JobRecord.due_at,
                JobRecord.id,
            )
            .limit(limit)
        )
    )
    if not ids:
        return []
    claimed_ids = session.scalars(
        update(JobRecord)
        .where(
            JobRecord.id.in_(ids),
            JobRecord.status == "PENDING",
            JobRecord.scenario_id.in_(
                select(ScenarioRecord.id).where(ScenarioRecord.enabled.is_(True))
            ),
        )
        .values(
            status="RUNNING",
            lease_expires_at=now + timedelta(seconds=lease_seconds),
            attempts=JobRecord.attempts + 1,
        )
        .returning(JobRecord.id)
    ).all()
    by_id = {
        job.id: job
        for job in session.scalars(
            select(JobRecord).where(JobRecord.id.in_(claimed_ids))
        )
    }
    claimed = [by_id[job_id] for job_id in ids if job_id in by_id]
    for job in claimed:
        session.add(
            RunRecord(
                job_id=job.id,
                started_at=now,
                status="RUNNING",
            )
        )
    session.flush()
    return claimed


def _finish_run(session: Session, job_id: int, now: datetime, status: str) -> None:
    run = session.scalar(
        select(RunRecord)
        .where(RunRecord.job_id == job_id, RunRecord.status == "RUNNING")
        .order_by(RunRecord.id.desc())
        .limit(1)
    )
    if run is None:
        raise ValueError("no running execution for this job")
    run.status = status
    run.finished_at = now


def complete_job(
    session: Session, job: JobRecord, *, now: datetime, interval_minutes: int
) -> None:
    """Return a successful recurring job to the pending queue."""
    now = _utc(now)
    if job.status != "RUNNING":
        raise ValueError("job must be running")
    if not 15 <= interval_minutes <= 10080:
        raise ValueError("interval_minutes must be within 15..10080")
    _finish_run(session, job.id, now, "COMPLETED")
    job.due_at = now + timedelta(minutes=interval_minutes)
    job.status = "PENDING"
    job.lease_expires_at = None
    job.attempts = 0
    session.flush()


def fail_job(
    session: Session,
    job: JobRecord,
    *,
    now: datetime,
    retryable: bool,
    max_attempts: int = 3,
) -> None:
    """Retry temporary failures, never busy-loop on access restrictions."""
    now = _utc(now)
    if job.status != "RUNNING":
        raise ValueError("job must be running")
    if max_attempts < 1:
        raise ValueError("max_attempts must be positive")
    _finish_run(session, job.id, now, "FAILED")
    job.lease_expires_at = None
    if retryable and job.attempts < max_attempts:
        job.status = "PENDING"
        delay = min(3600, 60 * 2 ** (job.attempts - 1))
        job.due_at = now + timedelta(seconds=delay)
    else:
        job.status = "PAUSED"
    session.flush()


def recover_expired(session: Session, *, now: datetime) -> int:
    """Restore expired in-flight work after process crash."""
    now = _utc(now)
    expired = list(
        session.scalars(
            select(JobRecord).where(
                JobRecord.status == "RUNNING",
                JobRecord.lease_expires_at <= now,
            )
        )
    )
    for job in expired:
        _finish_run(session, job.id, now, "INTERRUPTED")
        job.status = "PENDING"
        job.lease_expires_at = None
    session.flush()
    return len(expired)


def pause_job(session: Session, job: JobRecord) -> None:
    if job.status == "RUNNING":
        raise ValueError("cannot pause a running job without cancellation")
    job.status = "PAUSED"
    session.flush()


def resume_job(session: Session, job: JobRecord, *, due_at: datetime) -> None:
    if job.status != "PAUSED":
        raise ValueError("only a paused job can be resumed")
    job.status = "PENDING"
    job.due_at = _utc(due_at)
    session.flush()
