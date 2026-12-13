"""Safe notification dispatch CLI; dry-run unless explicit opt-in."""

import argparse
import asyncio
import json
import secrets
from datetime import datetime, timezone
from pathlib import Path

from alembic import command
from alembic.config import Config

from app.database import create_local_engine, session_factory
from app.notifications.dispatch import dispatch_confirmed
from app.notifications.email import EmailTransport
from app.notifications.telegram import (
    TelegramDeliveryError,
    UrlLibTelegramClient,
    make_telegram_transport,
)
from app.notifications.telegram_menu import run_menu
from app.notifications.telegram_pairing import discover_chat, load_chat, save_chat
from app.settings import SettingsError, load_settings


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Price Hunter confirmed alert delivery"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--send-confirmed", action="store_true")
    mode.add_argument("--pair-telegram", action="store_true")
    mode.add_argument("--test-telegram", action="store_true")
    mode.add_argument("--telegram-menu", action="store_true")
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--limit", type=int, default=20)
    args = parser.parse_args()
    if not 1 <= args.limit <= 100:
        parser.error("--limit must be 1..100")
    try:
        settings = load_settings(env_file=args.env_file)
    except SettingsError as error:
        parser.error(str(error))
    telegram = None
    email = None
    token = settings.telegram_bot_token
    chat_id = settings.telegram_chat_id
    pairing_file = settings.data_dir / "telegram-pairing.json"

    if args.pair_telegram:
        if token is None:
            parser.error("set PRICEHUNTER_TELEGRAM_BOT_TOKEN in your local .env")
        if chat_id is not None:
            parser.error("unset PRICEHUNTER_TELEGRAM_CHAT_ID to pair automatically")
        challenge = secrets.token_urlsafe(18)
        try:
            input(
                f"Send /start {challenge} to your bot in a private chat, "
                "then press Enter here: "
            )
            paired_id = asyncio.run(
                discover_chat(UrlLibTelegramClient(), token, challenge)
            )
            save_chat(pairing_file, token, paired_id)
        except (EOFError, KeyboardInterrupt):
            parser.error("pairing requires an interactive terminal")
        except TelegramDeliveryError as error:
            parser.error(f"Telegram pairing failed ({error.code})")
        except OSError:
            parser.error("could not save the local Telegram pairing")
        print("Telegram private chat paired successfully.")
        return

    if token is not None:
        try:
            if chat_id is None:
                chat_id = load_chat(pairing_file, token)
        except TelegramDeliveryError as error:
            parser.error(f"Telegram pairing file invalid ({error.code})")
        if chat_id is not None:
            telegram = make_telegram_transport(token, chat_id)

    if args.test_telegram:
        if telegram is None:
            parser.error("configure Telegram bot token and pair a chat first")
        try:
            asyncio.run(
                telegram.send(
                    "Price Hunter: тестовое уведомление. "
                    "Telegram-бот подключён, отправка работает."
                )
            )
        except TelegramDeliveryError as error:
            parser.error(f"Telegram test send failed ({error.code})")
        print("Test notification sent successfully.")
        return
    if settings.smtp_host and settings.email_from and settings.email_to:
        email = EmailTransport(
            host=settings.smtp_host,
            port=settings.smtp_port,
            sender=settings.email_from.get_secret_value(),
            recipient=settings.email_to.get_secret_value(),
            username=settings.smtp_username,
            password=settings.smtp_password,
        )
    if args.send_confirmed and telegram is None and email is None:
        parser.error("no complete Telegram or email transport is configured")
    if args.telegram_menu and (
        telegram is None or settings.telegram_chat_id is not None
    ):
        parser.error(
            "pair a private chat with --pair-telegram before starting the menu"
        )
    engine = create_local_engine(settings)
    try:
        config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
        config.set_main_option("sqlalchemy.url", settings.database_url)
        command.upgrade(config, "head")
        if args.telegram_menu:
            print("Telegram menu running. Send /menu in the paired chat.", flush=True)
            try:
                asyncio.run(run_menu(session_factory(engine), telegram))
            except KeyboardInterrupt:
                return
            except TelegramDeliveryError as error:
                parser.error(f"Telegram menu stopped ({error.code})")
            return
        summary = asyncio.run(
            dispatch_confirmed(
                session_factory(engine),
                now=datetime.now(timezone.utc),
                telegram=telegram,
                email=email,
                send_enabled=args.send_confirmed,
                limit=args.limit,
            )
        )
        print(json.dumps(summary.__dict__))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
