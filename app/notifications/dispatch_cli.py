"""Safe notification dispatch CLI; dry-run unless explicit opt-in."""

import argparse
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

from alembic import command
from alembic.config import Config

from app.database import create_local_engine, session_factory
from app.notifications.dispatch import dispatch_confirmed
from app.notifications.email import EmailTransport
from app.notifications.telegram import make_telegram_transport
from app.settings import SettingsError, load_settings


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Price Hunter confirmed alert delivery"
    )
    parser.add_argument("--send-confirmed", action="store_true")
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
    if settings.telegram_bot_token and settings.telegram_chat_id:
        telegram = make_telegram_transport(
            settings.telegram_bot_token, settings.telegram_chat_id
        )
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
    engine = create_local_engine(settings)
    try:
        config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
        config.set_main_option("sqlalchemy.url", settings.database_url)
        command.upgrade(config, "head")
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
