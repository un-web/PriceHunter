"""SQLite engine factory with local paths, WAL and enforced foreign keys."""

from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.settings import AppSettings


def create_local_engine(settings: AppSettings) -> Engine:
    """Create a local database engine; caller manages engine lifetime."""
    db_url = settings.database_url
    if not db_url.startswith("sqlite:///"):
        raise ValueError("only local SQLite file URLs are supported")
    db_path = Path(db_url.removeprefix("sqlite:///"))
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(db_url, connect_args={"timeout": 30})

    @event.listens_for(engine, "connect")
    def sqlite_pragmas(dbapi_connection: object, connection_record: object) -> None:
        del connection_record
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

    return engine


def session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)
