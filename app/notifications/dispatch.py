"""Explicit, confirmed-only delivery of the persisted outbox.

Default mode is a read-only preview. Actual network sends require
send_enabled=True and explicitly configured transports. Never dispatch
unverified listing-only anomalies.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.database.models import (
    AnomalyRecord,
    NotificationOutboxRecord,
    ObservationRecord,
    PriceHistoryRecord,
)
from app.notifications.email import EmailDeliveryError
from app.notifications.outbox import (
    claim_due,
    mark_delivered,
    mark_permanent_failure,
    mark_retry,
)
from app.notifications.telegram import TelegramDeliveryError


class TelegramSender(Protocol):
    async def send(self, message: str) -> None: ...


class EmailSender(Protocol):
    async def send(self, *, subject: str, text: str) -> None: ...


@dataclass(frozen=True)
class DeliverySummary:
    eligible: int
    claimed: int
    delivered: int
    retried: int
    failed: int
    dry_run: bool


def _message(session: Session, item: NotificationOutboxRecord) -> str:
    anomaly = session.get(AnomalyRecord, item.anomaly_id)
    if anomaly is None or anomaly.verification_status != "confirmed":
        raise ValueError("unverified anomaly cannot be delivered")
    obs = session.get(ObservationRecord, anomaly.observation_id)
    if obs is None:
        raise ValueError("missing observation")
    price = session.scalar(
        select(PriceHistoryRecord).where(PriceHistoryRecord.observation_id == obs.id)
    )
    if price is None:
        raise ValueError("missing price history")
    rubles = Decimal(price.price_minor) / Decimal(100)
    return (
        "Price Hunter: подтверждённая ценовая аномалия\n"
        f"Папка: {anomaly.evidence.get('folder') or 'Без папки'}\n"
        f"Сценарий: {anomaly.evidence.get('scenario_name') or 'не указан'}\n"
        f"Товар: {(obs.title or 'Без названия')[:160]}\n"
        f"Цена каталога: {rubles:.2f} {price.currency}\n"
        f"Отклонение: {anomaly.deviation_percent}%\n"
        f"Метод: {anomaly.method}\n"
        f"Регион: {obs.region or 'не установлен'}\n"
        "Цена отображается в каталоге и может отличаться от цены оформления.\n"
        f"Источник: {obs.source_url[:700]}"
    )


async def dispatch_confirmed(
    factory: sessionmaker[Session],
    *,
    now: datetime,
    telegram: TelegramSender | None = None,
    email: EmailSender | None = None,
    send_enabled: bool = False,
    limit: int = 20,
) -> DeliverySummary:
    """Preview or dispatch confirmed messages, each transport independently."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone aware")
    if not 1 <= limit <= 100:
        raise ValueError("limit must be within 1..100")
    now = now.astimezone(timezone.utc)
    channels = tuple(
        channel
        for channel, transport in (("telegram", telegram), ("email", email))
        if transport is not None
    )
    with factory() as session:
        query = (
            select(NotificationOutboxRecord.id)
            .join(
                AnomalyRecord,
                AnomalyRecord.id == NotificationOutboxRecord.anomaly_id,
            )
            .where(
                AnomalyRecord.verification_status == "confirmed",
                NotificationOutboxRecord.status == "pending",
                (
                    NotificationOutboxRecord.next_attempt_at.is_(None)
                    | (NotificationOutboxRecord.next_attempt_at <= now)
                ),
            )
        )
        if channels:
            query = query.where(NotificationOutboxRecord.channel.in_(channels))
        eligible = len(list(session.scalars(query.limit(limit))))
    if not send_enabled:
        return DeliverySummary(eligible, 0, 0, 0, 0, True)
    if not channels:
        raise ValueError("no notification transport is configured")
    with factory.begin() as session:
        items = claim_due(
            session,
            now=now,
            limit=limit,
            channels=channels,
            verified_only=True,
        )
        claimed_ids = [(row.id, row.channel) for row in items]

    delivered = retried = failed = 0
    for item_id, channel in claimed_ids:
        try:
            with factory() as session:
                item = session.get(NotificationOutboxRecord, item_id)
                text = _message(session, item)
            if channel == "telegram":
                await telegram.send(text)
            else:
                await email.send(subject="Price Hunter: аномалия цены", text=text)
        except (TelegramDeliveryError, EmailDeliveryError) as error:
            retryable = error.retryable
            code = error.code
        except Exception:
            retryable = True
            code = "DELIVERY_OR_DATA_FAILURE"
        else:
            retryable = False
            code = ""
        with factory.begin() as session:
            item = session.get(NotificationOutboxRecord, item_id)
            if not code:
                mark_delivered(session, item, now=now)
                delivered += 1
            elif retryable:
                mark_retry(session, item, now=now, error_code=code)
                retried += 1
            else:
                mark_permanent_failure(session, item, error_code=code)
                failed += 1
    return DeliverySummary(
        eligible, len(claimed_ids), delivered, retried, failed, False
    )
