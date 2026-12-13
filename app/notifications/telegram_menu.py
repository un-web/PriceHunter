"""Opt-in management commands for the paired private Telegram chat."""

import asyncio
import json
import re
from decimal import Decimal
from time import time

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.database.models import (
    AnomalyRecord,
    JobRecord,
    ObservationRecord,
    OfferRecord,
    PriceHistoryRecord,
    RunRecord,
    ScenarioRecord,
)
from app.notifications.telegram import TelegramDeliveryError, TelegramTransport

MENU = {
    "keyboard": [
        [{"text": "Статус"}, {"text": "Тест уведомлений"}],
        [{"text": "Сценарии"}, {"text": "Последние ошибки"}],
        [{"text": "Аномалии"}],
        [{"text": "Пауза сценария"}, {"text": "Возобновление"}],
    ],
    "resize_keyboard": True,
    "is_persistent": True,
}
HELP = (
    "Меню Price Hunter. Откройте «Сценарии», чтобы узнать номер сценария.\n"
    "Пауза: /pause 12\nВозобновление: /resume 12"
)
PAGE_SIZE = 15


def _set_enabled(session: Session, scenario_id: int, enabled: bool) -> str:
    running = select(JobRecord.id).where(
        JobRecord.scenario_id == scenario_id, JobRecord.status == "RUNNING"
    )
    changed = session.execute(
        update(ScenarioRecord)
        .where(ScenarioRecord.id == scenario_id, ~running.exists())
        .values(
            enabled=enabled,
            config=func.json_set(
                ScenarioRecord.config,
                "$.enabled",
                func.json("true" if enabled else "false"),
            ),
        )
        .returning(ScenarioRecord.id)
    ).scalar_one_or_none()
    if changed is None:
        if session.get(ScenarioRecord, scenario_id) is None:
            return "Сценарий не найден."
        return "Сценарий сейчас выполняется. Повторите после завершения."
    if enabled:
        return f"Сценарий №{scenario_id} включён. Задания, остановленные из-за ошибок, сохраняют свой статус."
    return f"Сценарий №{scenario_id} на паузе."


def _recent_anomalies(session: Session) -> str:
    rows = session.execute(
        select(
            AnomalyRecord.id,
            AnomalyRecord.deviation_percent,
            AnomalyRecord.verification_status,
            ObservationRecord.title,
            OfferRecord.marketplace_id,
            PriceHistoryRecord.price_minor,
            PriceHistoryRecord.currency,
        )
        .join(ObservationRecord, ObservationRecord.id == AnomalyRecord.observation_id)
        .join(OfferRecord, OfferRecord.id == ObservationRecord.offer_id)
        .outerjoin(
            PriceHistoryRecord,
            PriceHistoryRecord.observation_id == ObservationRecord.id,
        )
        .order_by(ObservationRecord.observed_at.desc(), AnomalyRecord.id.desc())
        .limit(10)
    )
    labels = {
        "confirmed": "подтверждена",
        "unverified": "не подтверждена",
        "rejected": "отклонена",
    }
    lines = []
    for anomaly_id, deviation, status, title, market, minor, currency in rows:
        title = " ".join((title or "").split())[:100] or "Без названия"
        price = (
            f"{Decimal(minor) / 100:.2f} {currency}"
            if minor is not None
            else "цена неизвестна"
        )
        lines.append(
            f"№{anomaly_id} · {title}\n"
            f"{market} · {price} · отклонение {deviation}% · "
            f"{labels.get(status, 'статус неизвестен')}"
        )
    if not lines:
        return "В базе пока нет аномалий."
    return "Последние аномалии в базе\n\n" + "\n\n".join(lines)


def respond(factory: sessionmaker[Session], command: str) -> str:
    if command in ("Статус", "/status"):
        return "Telegram подключён. Меню управления работает."
    if command in ("Тест уведомлений", "/test"):
        return "Price Hunter: тестовое уведомление."
    if command in ("Аномалии", "/anomalies"):
        with factory() as session:
            return _recent_anomalies(session)
    if command in ("Последние ошибки", "/errors"):
        with factory() as session:
            rows = session.execute(
                select(
                    RunRecord.id,
                    JobRecord.scenario_id,
                    JobRecord.marketplace_id,
                    RunRecord.status,
                )
                .join(JobRecord)
                .where(RunRecord.status.in_(("FAILED", "INTERRUPTED")))
                .order_by(RunRecord.id.desc())
                .limit(10)
            ).all()
        return (
            "\n".join(
                f"Запуск №{run}: сценарий №{scenario}, {market}, {status}"
                for run, scenario, market, status in rows
            )
            or "Сбоев сбора пока нет."
        )
    if command == "Пауза сценария":
        return "Отправьте /pause 12, подставив номер из списка «Сценарии»."
    if command == "Возобновление":
        return "Отправьте /resume 12, подставив номер из списка «Сценарии»."
    if command == "Сценарии":
        command = "/scenarios"
    result = re.fullmatch(r"/scenarios(?: ([1-9][0-9]{0,3}))?", command)
    if result:
        page = int(result[1] or "1")
        with factory() as session:
            rows = session.scalars(
                select(ScenarioRecord)
                .order_by(ScenarioRecord.id)
                .offset((page - 1) * PAGE_SIZE)
                .limit(PAGE_SIZE + 1)
            ).all()
            lines = [
                f"№{row.id} · {'включён' if row.enabled else 'на паузе'} · {row.name[:75]}"
                for row in rows[:PAGE_SIZE]
            ]
        if len(rows) > PAGE_SIZE:
            lines.append(f"Следующая страница: /scenarios {page + 1}")
        return "\n".join([*(lines or ["На этой странице нет сценариев."]), "", HELP])
    result = re.fullmatch(r"/(pause|resume) ([1-9][0-9]{0,17})", command)
    if result:
        with factory.begin() as session:
            return _set_enabled(session, int(result[2]), result[1] == "resume")
    return HELP


def _command(update_data: dict, chat_id: str, started_at: int) -> str | None:
    message = update_data.get("message")
    if not isinstance(message, dict):
        return None
    chat = message.get("chat")
    date = message.get("date")
    text = message.get("text")
    if (
        isinstance(chat, dict)
        and chat.get("type") == "private"
        and type(chat.get("id")) is int
        and str(chat["id"]) == chat_id
        and type(date) is int
        and date > started_at
        and isinstance(text, str)
    ):
        return text.strip()
    return None


async def run_menu(factory: sessionmaker[Session], telegram: TelegramTransport) -> None:
    token = telegram.bot_token.get_secret_value()
    chat_id = telegram.chat_id.get_secret_value()
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token) or not re.fullmatch(
        r"[1-9][0-9]*", chat_id
    ):
        raise TelegramDeliveryError("MENU_REQUIRES_PRIVATE_CHAT", False)

    started_at = int(time())
    params = {"allowed_updates": '["message"]', "timeout": "25", "limit": "100"}
    while True:
        try:
            status, response = await telegram.client.post(
                f"https://api.telegram.org/bot{token}/getUpdates", params, timeout=35
            )
        except TelegramDeliveryError as error:
            if not error.retryable:
                raise
            await asyncio.sleep(10)
            continue
        if status == 409:
            raise TelegramDeliveryError("WEBHOOK_OR_OTHER_POLLER_ACTIVE", False)
        if status == 429 or status >= 500:
            await asyncio.sleep(60)
            continue
        updates = response.get("result") if isinstance(response, dict) else None
        if (
            status != 200
            or not isinstance(updates, list)
            or response.get("ok") is not True
        ):
            raise TelegramDeliveryError("GET_UPDATES_FAILED", False)
        for entry in updates:
            if not isinstance(entry, dict) or type(entry.get("update_id")) is not int:
                continue
            offset = entry["update_id"] + 1
            if offset <= int(params.get("offset", "0")):
                continue
            command = _command(entry, chat_id, started_at)
            if command is not None:
                try:
                    await telegram.send(
                        respond(factory, command), reply_markup=json.dumps(MENU)
                    )
                except TelegramDeliveryError as error:
                    if not error.retryable:
                        raise
                    # A command may already be committed. Avoid executing it again.
                    await asyncio.sleep(60)
            params["offset"] = str(offset)
