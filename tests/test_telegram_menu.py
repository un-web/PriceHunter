import asyncio
import json
from datetime import datetime, timezone

import pytest
from pydantic import SecretStr

from app.database import create_local_engine, session_factory
from app.database.models import (
    AnomalyRecord,
    Base,
    JobRecord,
    MarketplaceRecord,
    ObservationRecord,
    OfferRecord,
    PriceHistoryRecord,
    ScenarioRecord,
)
from app.notifications.telegram import TelegramDeliveryError, TelegramTransport
from app.notifications.telegram_menu import respond, run_menu
from app.scheduler import claim_due
from app.settings import AppSettings

NOW = datetime(2026, 12, 13, tzinfo=timezone.utc)


@pytest.fixture
def factory(tmp_path):
    engine = create_local_engine(
        AppSettings(database_url=f"sqlite:///{tmp_path / 'menu.sqlite3'}")
    )
    Base.metadata.create_all(engine)
    store = session_factory(engine)
    with store.begin() as session:
        session.add_all(
            [
                MarketplaceRecord(id="ozon"),
                ScenarioRecord(
                    id=1, name="SSD", enabled=True, config={"enabled": True}
                ),
            ]
        )
        session.flush()
        session.add(JobRecord(scenario_id=1, marketplace_id="ozon", due_at=NOW))
    try:
        yield store
    finally:
        engine.dispose()


def test_pause_and_resume_preserve_queue(factory):
    assert "SSD" in respond(factory, "Сценарии")
    assert "на паузе" in respond(factory, "/pause 1")
    with factory.begin() as session:
        assert session.get(ScenarioRecord, 1).config["enabled"] is False
        assert claim_due(session, now=NOW) == []
    assert "включён" in respond(factory, "/resume 1")
    with factory.begin() as session:
        assert session.get(ScenarioRecord, 1).config["enabled"] is True
        assert len(claim_due(session, now=NOW)) == 1
    assert "сейчас выполняется" in respond(factory, "/pause 1")


def test_resume_preserves_job_stopped_by_scheduler(factory):
    respond(factory, "/pause 1")
    with factory.begin() as session:
        session.get(JobRecord, 1).status = "PAUSED"
    respond(factory, "/resume 1")
    with factory.begin() as session:
        assert claim_due(session, now=NOW) == []
        assert session.get(JobRecord, 1).status == "PAUSED"


def test_bot_accepts_only_new_commands_in_bound_private_chat(factory, monkeypatch):
    monkeypatch.setattr("app.notifications.telegram_menu.time", lambda: 10)

    def message(number, chat, date, text, kind="private"):
        return {
            "update_id": number,
            "message": {"chat": {"id": chat, "type": kind}, "date": date, "text": text},
        }

    class Client:
        sent = []

        async def post(self, url, data, timeout):
            if url.endswith("/sendMessage"):
                self.sent.append(data.copy())
                return 200, {"ok": True}
            if "offset" in data:
                assert data["offset"] == "6"
                return 409, {}
            return 200, {
                "ok": True,
                "result": [
                    message(1, 42, 9, "/pause 1"),
                    message(2, 43, 11, "/pause 1"),
                    message(3, 42, 11, "/pause 1", "group"),
                    message(4, 42, 11, "/menu"),
                    message(5, 42, 12, "/status"),
                ],
            }

    client = Client()
    bot = TelegramTransport(SecretStr("123:dummy"), SecretStr("42"), client)
    with pytest.raises(TelegramDeliveryError, match="WEBHOOK_OR_OTHER_POLLER_ACTIVE"):
        asyncio.run(run_menu(factory, bot))
    assert len(client.sent) == 2
    assert all(sent["chat_id"] == "42" for sent in client.sent)
    assert json.loads(client.sent[0]["reply_markup"])["keyboard"]
    with factory() as session:
        assert session.get(ScenarioRecord, 1).enabled


def test_recent_anomalies_show_catalog_price_and_verification(factory):
    assert "нет аномалий" in respond(factory, "Аномалии")
    with factory.begin() as session:
        offer = OfferRecord(
            marketplace_id="ozon", source_id="demo", url="https://example.test/offer"
        )
        session.add(offer)
        session.flush()
        for index in range(11):
            observation = ObservationRecord(
                offer_id=offer.id,
                observed_at=NOW,
                title=f"SSD {index:02d}",
                source_url=offer.url,
                parse_status="ok",
            )
            session.add(observation)
            session.flush()
            session.add_all(
                [
                    PriceHistoryRecord(
                        observation_id=observation.id,
                        offer_id=offer.id,
                        price_minor=399950,
                        currency="RUB",
                        price_condition="public_listing",
                        observed_at=NOW,
                    ),
                    AnomalyRecord(
                        observation_id=observation.id,
                        method="manual_threshold",
                        deviation_percent="35",
                        verification_status="confirmed"
                        if index == 10
                        else "unverified",
                    ),
                ]
            )

    reply = respond(factory, "/anomalies")
    assert reply.index("SSD 10") < reply.index("SSD 01")
    assert "SSD 00" not in reply
    assert "3999.50 RUB · отклонение 35% · подтверждена" in reply
    assert "не подтверждена" in reply
