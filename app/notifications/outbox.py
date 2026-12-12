"""Persistent per-channel outbox, designed for a single local worker.

Caller must commit transactions after each operation. In particular, commit
a claim before attempting external delivery. Duplicated sends are still
possible if a process crashes after a remote send but before marking success.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.database.models import AnomalyRecord, NotificationOutboxRecord


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("timestamp must be timezone aware")
    return value.astimezone(timezone.utc)


def enqueue(
    session: Session,
    *,
    anomaly_id: int,
    channel: str,
    idempotency_key: str,
) -> NotificationOutboxRecord:
    """Create one event for each anomaly+channel+significant price change."""
    if channel not in {"telegram", "email"}:
        raise ValueError("unsupported notification channel")
    if not idempotency_key.strip():
        raise ValueError("idempotency_key is required")
    old = session.scalar(
        select(NotificationOutboxRecord).where(
            NotificationOutboxRecord.channel == channel,
            NotificationOutboxRecord.idempotency_key == idempotency_key,
        )
    )
    if old is not None:
        if old.anomaly_id != anomaly_id:
            raise ValueError("idempotency key already belongs to another anomaly")
        return old
    row = NotificationOutboxRecord(
        anomaly_id=anomaly_id,
        channel=channel,
        idempotency_key=idempotency_key,
        status="pending",
        attempts=0,
    )
    session.add(row)
    session.flush()
    return row


def claim_due(
    session: Session,
    *,
    now: datetime,
    limit: int = 20,
    channels: tuple[str, ...] | None = None,
    verified_only: bool = False,
) -> list[NotificationOutboxRecord]:
    """Claim due messages; optionally restrict to confirmed anomalies and channels."""
    now = _utc(now)
    if not 1 <= limit <= 100:
        raise ValueError("limit must be within 1..100")
    if channels is not None and not channels:
        return []
    query = select(NotificationOutboxRecord.id)
    if verified_only:
        query = query.join(
            AnomalyRecord, AnomalyRecord.id == NotificationOutboxRecord.anomaly_id
        ).where(AnomalyRecord.verification_status == "confirmed")
    if channels is not None:
        query = query.where(NotificationOutboxRecord.channel.in_(channels))
    query = (
        query.where(
            NotificationOutboxRecord.status == "pending",
            (
                (NotificationOutboxRecord.next_attempt_at.is_(None))
                | (NotificationOutboxRecord.next_attempt_at <= now)
            ),
        )
        .order_by(NotificationOutboxRecord.id)
        .limit(limit)
    )
    ids = list(session.scalars(query))
    if not ids:
        return []
    session.execute(
        update(NotificationOutboxRecord)
        .where(
            NotificationOutboxRecord.id.in_(ids),
            NotificationOutboxRecord.status == "pending",
        )
        .values(status="sending", attempts=NotificationOutboxRecord.attempts + 1)
    )
    return list(
        session.scalars(
            select(NotificationOutboxRecord)
            .where(
                NotificationOutboxRecord.id.in_(ids),
                NotificationOutboxRecord.status == "sending",
            )
            .order_by(NotificationOutboxRecord.id)
        )
    )


def mark_delivered(
    session: Session, record: NotificationOutboxRecord, *, now: datetime
) -> None:
    if record.status != "sending":
        raise ValueError("only a claimed message can be delivered")
    record.status = "sent"
    record.sent_at = _utc(now)
    record.next_attempt_at = None
    record.last_error = None
    session.flush()


def mark_retry(
    session: Session,
    record: NotificationOutboxRecord,
    *,
    now: datetime,
    error_code: str,
    max_attempts: int = 5,
) -> None:
    """Apply bounded exponential retry, recording only safe error codes."""
    if record.status != "sending":
        raise ValueError("only a claimed message can be retried")
    if max_attempts < 1:
        raise ValueError("max_attempts must be positive")
    if (
        not error_code
        or len(error_code) > 80
        or not error_code.replace("_", "").isalnum()
    ):
        raise ValueError("error_code must be a non-secret identifier")
    record.last_error = error_code
    if record.attempts >= max_attempts:
        record.status = "failed"
        record.next_attempt_at = None
    else:
        record.status = "pending"
        delay = min(3600, 30 * (2 ** max(0, record.attempts - 1)))
        record.next_attempt_at = _utc(now) + timedelta(seconds=delay)
    session.flush()


def mark_permanent_failure(
    session: Session, record: NotificationOutboxRecord, *, error_code: str
) -> None:
    """Stop retrying a nonrecoverable delivery error."""
    if record.status != "sending":
        raise ValueError("only a claimed message can be failed")
    if not error_code or not error_code.replace("_", "").isalnum():
        raise ValueError("error_code must be non-secret")
    record.status = "failed"
    record.last_error = error_code[:80]
    record.next_attempt_at = None
    session.flush()


def recover_inflight(session: Session) -> int:
    """Restore undelivered in-flight claims after process restart."""
    result = session.execute(
        update(NotificationOutboxRecord)
        .where(NotificationOutboxRecord.status == "sending")
        .values(status="pending")
    )
    return result.rowcount
