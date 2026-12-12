"""Bind a Telegram private chat using a one-time challenge from the local CLI."""

import hashlib
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

from pydantic import SecretStr

from app.notifications.telegram import TelegramDeliveryError, TelegramHttpClient


def _token_fingerprint(token: SecretStr) -> str:
    return hashlib.sha256(token.get_secret_value().encode()).hexdigest()


def load_paired_chat(path: Path, token: SecretStr) -> SecretStr | None:
    try:
        binding = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        raise TelegramDeliveryError("PAIRING_FILE_INVALID", False) from None
    if not isinstance(binding, dict):
        raise TelegramDeliveryError("PAIRING_FILE_INVALID", False)
    if binding.get("token_fingerprint") != _token_fingerprint(token):
        return None
    chat_id = binding.get("chat_id")
    if type(chat_id) is not int or chat_id <= 0:
        raise TelegramDeliveryError("PAIRING_FILE_INVALID", False)
    return SecretStr(str(chat_id))


def save_paired_chat(path: Path, token: SecretStr, chat_id: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as file:
        temporary = Path(file.name)
        try:
            json.dump(
                {"token_fingerprint": _token_fingerprint(token), "chat_id": chat_id},
                file,
            )
            file.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


async def discover_chat(
    client: TelegramHttpClient, token: SecretStr, challenge: str
) -> int:
    secret = token.get_secret_value()
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", secret):
        raise TelegramDeliveryError("INVALID_BOT_TOKEN_FORMAT", False)
    url = f"https://api.telegram.org/bot{secret}/getUpdates"
    params = {"allowed_updates": '["message"]', "limit": "100", "timeout": "1"}
    for _ in range(10):
        status, response = await client.post(url, params, timeout=5)
        if status == 409:
            raise TelegramDeliveryError("WEBHOOK_OR_OTHER_POLLER_ACTIVE", False)
        updates = response.get("result") if isinstance(response, dict) else None
        if (
            status != 200
            or not isinstance(updates, list)
            or response.get("ok") is not True
        ):
            raise TelegramDeliveryError(
                "GET_UPDATES_FAILED", status == 429 or status >= 500
            )

        for update in updates:
            chat_id = _matching_chat(update, challenge)
            if chat_id is not None:
                return chat_id
        if len(updates) < 100:
            raise TelegramDeliveryError("PAIRING_MESSAGE_NOT_FOUND", True)
        update_ids = [
            update["update_id"]
            for update in updates
            if isinstance(update, dict) and type(update.get("update_id")) is int
        ]
        if not update_ids:
            raise TelegramDeliveryError("GET_UPDATES_FAILED", True)
        params["offset"] = str(max(update_ids) + 1)

    raise TelegramDeliveryError("PAIRING_BACKLOG_LIMIT", True)


def _matching_chat(update: object, challenge: str) -> int | None:
    message = update.get("message") if isinstance(update, dict) else None
    if not isinstance(message, dict) or message.get("text") != f"/start {challenge}":
        return None
    chat = message.get("chat")
    if not isinstance(chat, dict) or chat.get("type") != "private":
        return None
    chat_id = chat.get("id")
    return chat_id if type(chat_id) is int and chat_id > 0 else None
