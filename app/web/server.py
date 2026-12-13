"""Launch the read-only dashboard bound only to localhost."""

import argparse
from pathlib import Path

import uvicorn
from alembic import command
from alembic.config import Config

from app.database import create_local_engine, session_factory
from app.settings import SettingsError, load_settings
from app.web.dashboard import create_dashboard


def main() -> None:
    parser = argparse.ArgumentParser(description="Price Hunter local dashboard")
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("--port must be 1024..65535")
    try:
        settings = load_settings(env_file=args.env_file)
    except SettingsError as error:
        parser.error(str(error))
    engine = create_local_engine(settings)
    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", settings.database_url)
    command.upgrade(config, "head")
    dashboard = create_dashboard(\n        session_factory(engine), data_dir=settings.data_dir\n    )
    uvicorn.run(dashboard, host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
