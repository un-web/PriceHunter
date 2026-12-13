"""Telegram bot pairing and explicit test send, entirely offline in CI."""

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from app.notifications import dispatch_cli
from app.notifications.telegram import TelegramDeliveryError
from app.notifications.telegram_pairing import discover_chat, load_chat, save_chat

TOKEN = SecretStr("123:example-bot-token")
CHALLENGE = "example-test-challenge-123"


def update(chat_id: int, *, text: str = f"/start {CHALLENGE}", kind: str = "private"):
    return {
        "message": {
            "chat": {"id": chat_id, "type": kind},
            "text": text,
        }
    }


class UpdatesClient:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.calls = []

    async def post(self, url, data, timeout):
        assert url.endswith("/getUpdates")
        self.calls.append(data.copy())
        return next(self.responses)


def test_matching_private_chat_with_challenge() -> None:
    client = UpdatesClient(
        (
            200,
            {
                "ok": True,
                "result": [
                    update(11, kind="group"),
                    update(12, text="/start irrelevant"),
                    update(13),
                ],
            },
        )
    )
    assert asyncio.run(discover_chat(client, TOKEN, CHALLENGE)) == 13


def test_backlog_pagination() -> None:
    client = UpdatesClient(
        (200, {"ok": True, "result": [{"update_id": index} for index in range(100)]}),
        (200, {"ok": True, "result": [update(77)]}),
    )
    assert asyncio.run(discover_chat(client, TOKEN, CHALLENGE)) == 77
    assert client.calls[1]["offset"] == "100"


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (409, "WEBHOOK_OR_OTHER_POLLER_ACTIVE"),
        (429, "GET_UPDATES_FAILED"),
        (200, "PAIRING_MESSAGE_NOT_FOUND"),
    ],
)
def test_safe_pairing_error(status: int, code: str) -> None:
    client = UpdatesClient((status, {"ok": True, "result": []}))
    with pytest.raises(TelegramDeliveryError, match=code):
        asyncio.run(discover_chat(client, TOKEN, CHALLENGE))


def test_pairing_storage_tied_to_token(tmp_path: Path) -> None:
    path = tmp_path / "telegram-pairing.json"
    assert load_chat(path, TOKEN) is None
    save_chat(path, TOKEN, 1030123)
    assert load_chat(path, TOKEN).get_secret_value() == "1030123"
    assert load_chat(path, SecretStr("234:different")) is None
    contents = path.read_text(encoding="utf-8")
    assert TOKEN.get_secret_value() not in contents


def test_cli_pair_and_send_are_separate_from_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    dotenv = tmp_path / ".env"
    dotenv.write_text(
        f"PRICEHUNTER_DATA_DIR={tmp_path.as_posix()}\n"
        f"PRICEHUNTER_TELEGRAM_BOT_TOKEN={TOKEN.get_secret_value()}\n",
        encoding="utf-8",
    )
    for key in ("DATA_DIR", "DATABASE_URL", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        monkeypatch.delenv(f"PRICEHUNTER_{key}", raising=False)

    monkeypatch.setattr(dispatch_cli.secrets, "token_urlsafe", lambda _: CHALLENGE)
    monkeypatch.setattr("builtins.input", lambda prompt: "")
    monkeypatch.setattr(
        dispatch_cli,
        "discover_chat",
        lambda client, token, challenge: asyncio.sleep(0, result=1030123),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        ["price-hunter-dispatch", "--env-file", str(dotenv), "--pair-telegram"],
    )
    dispatch_cli.main()
    assert "paired successfully" in capsys.readouterr().out
    assert (tmp_path / "telegram-pairing.json").exists()
    assert not (tmp_path / "pricehunter.sqlite3").exists()

    messages = []

    class FakeTransport:
        async def send(self, message):
            messages.append(message)

    def fake_transport(token, chat_id):
        assert token.get_secret_value() == TOKEN.get_secret_value()
        assert chat_id.get_secret_value() == "1030123"
        return FakeTransport()

    monkeypatch.setattr(dispatch_cli, "make_telegram_transport", fake_transport)
    monkeypatch.setattr(
        sys,
        "argv",
        ["price-hunter-dispatch", "--env-file", str(dotenv), "--test-telegram"],
    )
    dispatch_cli.main()
    assert len(messages) == 1
    assert "тестовое уведомление" in messages[0]
    assert not (tmp_path / "pricehunter.sqlite3").exists()


def test_cli_refuses_test_send_without_configured_chat(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dotenv = tmp_path / ".env"
    dotenv.write_text("PRICEHUNTER_TELEGRAM_BOT_TOKEN=123:example\n", encoding="utf-8")
    for key in ("DATA_DIR", "DATABASE_URL", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        monkeypatch.delenv(f"PRICEHUNTER_{key}", raising=False)
    monkeypatch.setattr(
        sys,
        "argv",
        ["price-hunter-dispatch", "--env-file", str(dotenv), "--test-telegram"],
    )
    with pytest.raises(SystemExit) as raised:
        dispatch_cli.main()
    assert raised.value.code == 2
