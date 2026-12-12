"""Telegram notifications tested with a fake HTTP client (never the network)."""

import asyncio

import pytest
from pydantic import SecretStr

from app.notifications.telegram import (
    TelegramDeliveryError,
    TelegramTransport,
)


class FakeClient:
    def __init__(self, status: int = 200, ok: bool = True) -> None:
        self.status = status
        self.ok = ok
        self.calls: list[tuple[str, dict[str, str], float]] = []

    async def post(
        self, url: str, data: dict[str, str], timeout: float
    ) -> tuple[int, dict]:
        self.calls.append((url, data, timeout))
        return self.status, {"ok": self.ok}


def transport(fake: FakeClient) -> TelegramTransport:
    return TelegramTransport(
        bot_token=SecretStr("super-secret"),
        chat_id=SecretStr("123456"),
        client=fake,
    )


def test_success() -> None:
    fake = FakeClient()
    asyncio.run(transport(fake).send("SSD price anomaly"))
    assert len(fake.calls) == 1
    url, data, timeout = fake.calls[0]
    assert url.endswith("super-secret/sendMessage")
    assert data["chat_id"] == "123456"
    assert timeout == 10.0


@pytest.mark.parametrize(
    ("status", "retryable"),
    [(429, True), (503, True), (400, False)],
)
def test_http_errors_redacted(status: int, retryable: bool) -> None:
    with pytest.raises(TelegramDeliveryError) as raised:
        asyncio.run(transport(FakeClient(status=status)).send("alert"))
    assert raised.value.retryable == retryable
    assert "super-secret" not in str(raised.value)


def test_failed_response() -> None:
    with pytest.raises(TelegramDeliveryError, match="REMOTE_PERMANENT_ERROR"):
        asyncio.run(transport(FakeClient(ok=False)).send("alert"))


def test_empty_message_rejected_before_delivery() -> None:
    fake = FakeClient()
    with pytest.raises(ValueError):
        asyncio.run(transport(fake).send(""))
    assert not fake.calls


def test_missing_credentials() -> None:
    from app.notifications.telegram import make_telegram_transport

    with pytest.raises(TelegramDeliveryError, match="CONFIG_MISSING"):
        make_telegram_transport(None, None)
