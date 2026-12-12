import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from app.notifications import dispatch_cli
from app.notifications.telegram import TelegramDeliveryError
from app.notifications.telegram_pairing import discover_chat, load_paired_chat

TOKEN = SecretStr("123:example")
CHALLENGE = "test-challenge"


def update(chat_id, *, chat_type="private", text=f"/start {CHALLENGE}"):
    return {"message": {"chat": {"id": chat_id, "type": chat_type}, "text": text}}


class UpdatesClient:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.calls = []

    async def post(self, url, data, timeout):
        assert url.endswith("/getUpdates")
        self.calls.append(data.copy())
        return next(self.responses)


def test_pairing_ignores_group_messages_and_unrelated_private_chats():
    client = UpdatesClient(
        (
            200,
            {
                "ok": True,
                "result": [
                    update(11, chat_type="group"),
                    update(12, text="/start old"),
                    update(13),
                ],
            },
        )
    )
    assert asyncio.run(discover_chat(client, TOKEN, CHALLENGE)) == 13


def test_pairing_scans_backlog_until_challenge():
    backlog = [{"update_id": index} for index in range(100)]
    client = UpdatesClient(
        (200, {"ok": True, "result": backlog}),
        (200, {"ok": True, "result": [update(13)]}),
    )
    assert asyncio.run(discover_chat(client, TOKEN, CHALLENGE)) == 13
    assert client.calls[1]["offset"] == "100"


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (409, "WEBHOOK_OR_OTHER_POLLER_ACTIVE"),
        (429, "GET_UPDATES_FAILED"),
        (200, "PAIRING_MESSAGE_NOT_FOUND"),
    ],
)
def test_pairing_reports_safe_errors(status, code):
    client = UpdatesClient((status, {"ok": True, "result": []}))
    with pytest.raises(TelegramDeliveryError, match=code):
        asyncio.run(discover_chat(client, TOKEN, CHALLENGE))


def test_cli_pairs_and_reuses_chat_with_only_bot_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
):
    dotenv = tmp_path / "test.env"
    dotenv.write_text(
        f"PRICEHUNTER_DATA_DIR={tmp_path}\n"
        f"PRICEHUNTER_TELEGRAM_BOT_TOKEN={TOKEN.get_secret_value()}\n",
        encoding="utf-8",
    )
    for key in ("DATA_DIR", "DATABASE_URL", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        monkeypatch.delenv(f"PRICEHUNTER_{key}", raising=False)
    monkeypatch.setattr(dispatch_cli.secrets, "token_urlsafe", lambda _: CHALLENGE)
    monkeypatch.setattr("builtins.input", lambda prompt: None)
    client = UpdatesClient((200, {"ok": True, "result": [update(13)]}))
    monkeypatch.setattr(dispatch_cli, "UrlLibTelegramClient", lambda: client)
    args = ["price-hunter-dispatch", "--env-file", str(dotenv)]
    monkeypatch.setattr(sys, "argv", [*args, "--pair-telegram"])
    dispatch_cli.main()

    path = tmp_path / "telegram-pairing.json"
    assert TOKEN.get_secret_value() not in path.read_text(encoding="utf-8")
    assert load_paired_chat(path, SecretStr("123:rotated")) is None

    async def dispatch(factory, *, telegram, send_enabled, **kwargs):
        assert telegram.chat_id.get_secret_value() == "13"
        assert not send_enabled
        return SimpleNamespace(eligible=0)

    monkeypatch.setattr(dispatch_cli, "dispatch_confirmed", dispatch)
    monkeypatch.setattr(sys, "argv", args)
    dispatch_cli.main()
    assert len(client.calls) == 1
    assert TOKEN.get_secret_value() not in capsys.readouterr().out
