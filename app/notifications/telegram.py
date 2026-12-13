"""Telegram Bot API transport; no direct send in tests or import time."""

import asyncio
import json
from dataclasses import dataclass
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from pydantic import SecretStr


@dataclass(frozen=True)
class TelegramDeliveryError(Exception):
    code: str
    retryable: bool

    def __str__(self) -> str:
        return self.code


class TelegramHttpClient(Protocol):
    async def post(
        self, url: str, data: dict[str, str], timeout: float
    ) -> tuple[int, dict]: ...


class UrlLibTelegramClient:
    """Transport implementation isolated behind a mocked client in CI."""

    async def post(
        self, url: str, data: dict[str, str], timeout: float
    ) -> tuple[int, dict]:
        def perform() -> tuple[int, dict]:
            request = Request(
                url,
                data=urlencode(data).encode("utf-8"),
                method="POST",
            )
            try:
                with urlopen(request, timeout=timeout) as response:
                    return response.status, json.loads(response.read())
            except HTTPError as error:
                # The original exception may contain a bot token in its URL.
                return error.code, {}
            except (URLError, TimeoutError, ValueError):
                raise TelegramDeliveryError("NETWORK_FAILURE", True) from None

        return await asyncio.to_thread(perform)


@dataclass
class TelegramTransport:
    bot_token: SecretStr
    chat_id: SecretStr
    client: TelegramHttpClient
    timeout: float = 10.0

    async def send(self, message: str, *, reply_markup: str | None = None) -> None:
        if not message or len(message) > 4096:
            raise ValueError("Telegram message must have 1..4096 characters")
        if not 1 <= self.timeout <= 60:
            raise ValueError("timeout must be within 1..60 seconds")
        token = self.bot_token.get_secret_value()
        chat = self.chat_id.get_secret_value()
        if not token or not chat:
            raise TelegramDeliveryError("CONFIG_MISSING", False)
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        data = {"chat_id": chat, "text": message, "disable_web_page_preview": "true"}
        if reply_markup is not None:
            data["reply_markup"] = reply_markup
        try:
            status, response = await self.client.post(url, data, self.timeout)
        except TelegramDeliveryError:
            raise
        except Exception:
            raise TelegramDeliveryError("TRANSPORT_FAILURE", True) from None
        if status == 429 or status >= 500:
            raise TelegramDeliveryError("REMOTE_TEMPORARY_ERROR", True)
        if (
            status != 200
            or not isinstance(response, dict)
            or response.get("ok") is not True
        ):
            raise TelegramDeliveryError("REMOTE_PERMANENT_ERROR", False)


def make_telegram_transport(
    token: SecretStr | None, chat_id: SecretStr | None
) -> TelegramTransport:
    if token is None or chat_id is None:
        raise TelegramDeliveryError("CONFIG_MISSING", False)
    return TelegramTransport(token, chat_id, UrlLibTelegramClient())
