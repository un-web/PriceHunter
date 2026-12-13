"""Local Telegram private-chat pairing without publishing chat identifiers.

User manually sends a unique /start challenge to their bot. The program
reads Telegram updates; it never stores or prints the bot token.
"""

import hashlib
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

from pydantic import SecretStr

from app.notifications.telegram import TelegramDeliveryError, TelegramHttpClient


def _fingerprint(token: SecretStr) -> str:
    return hashlib.sha256(token.get_secret_value().encode("utf-8")).hexdigest()


def load_chat(path: Path, token: SecretStr) -> SecretStr | None:
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        raise TelegramDeliveryError("PAIRING_FILE_INVALID", False) from None
    if not isinstance(record, dict):
        raise TelegramDeliveryError("PAIRING_FILE_INVALID", False)
    if record.get("bot_fingerprint") != _fingerprint(token):
        return None
    identifier = record.get("chat_id")
    if type(identifier) is not int or identifier <= 0:
        raise TelegramDeliveryError("PAIRING_FILE_INVALID", False)
    return SecretStr(str(identifier))


def save_chat(path: Path, token: SecretStr, chat_id: int) -> None:
    if type(chat_id) is not int or chat_id <= 0:
        raise ValueError("private chat identifier must be positive")
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as handle:
        temporary = Path(handle.name)
        try:
            json.dump(
                {"bot_fingerprint": _fingerprint(token), "chat_id": chat_id},
                handle,
            )
            handle.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    try:
        path.chmod(0o600)
    except OSError:
        pass


def _matching_chat(update: object, challenge: str) -> int | None:
    message = update.get("message") if isinstance(update, dict) else None
    if not isinstance(message, dict) or message.get("text") != f"/start {challenge}":
        return None
    chat = message.get("chat")
    if not isinstance(chat, dict) or chat.get("type") != "private":
        return None
    identifier = chat.get("id")
    return identifier if type(identifier) is int and identifier > 0 else None


async def discover_chat(
    client: TelegramHttpClient, token: SecretStr, challenge: str
) -> int:
    secret = token.get_secret_value()
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", secret):
        raise TelegramDeliveryError("INVALID_BOT_TOKEN_FORMAT", False)
    if not re.fullmatch(r"[A-Za-z0-9_-]{16,80}", challenge):
        raise ValueError("invalid pairing challenge")
    url = f"https://api.telegram.org/bot{secret}/getUpdates"
    params = {"allowed_updates": '["message"]', "limit": "100", "timeout": "1"}
    for _ in range(10):
        try:
            status, response = await client.post(url, params, timeout=7)
        except TelegramDeliveryError:
            raise
        except Exception:
            raise TelegramDeliveryError("PAIRING_NETWORK_ERROR", True) from None
        if status == 409:
            raise TelegramDeliveryError("WEBHOOK_OR_OTHER_POLLER_ACTIVE", False)
        updates = response.get("result") if isinstance(response, dict) else None
        if (
            status != 200
            or response.get("ok") is not True
            or not isinstance(updates, list)
        ):
            raise TelegramDeliveryError(
                "GET_UPDATES_FAILED", status in (429, 500, 502, 503, 504)
            )
        for update in updates:
            chat_id = _matching_chat(update, challenge)
            if chat_id is not None:
                return chat_id
        if len(updates) < 100:
            raise TelegramDeliveryError("PAIRING_MESSAGE_NOT_FOUND", True)
        update_ids = [
            entry["update_id"]
            for entry in updates
            if isinstance(entry, dict) and type(entry.get("update_id")) is int
        ]
        if not update_ids:
            raise TelegramDeliveryError("GET_UPDATES_FAILED", True)
        params["offset"] = str(max(update_ids) + 1)
    raise TelegramDeliveryError("PAIRING_BACKLOG_LIMIT", True)
