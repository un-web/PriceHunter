"""Read-only local dashboard tests using temporary database and TestClient."""

from datetime import datetime, timezone
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.database import create_local_engine, session_factory
from app.database.models import (
    JobRecord,
    MarketplaceRecord,
    ScenarioRecord,
)
from app.settings import AppSettings
from app.web import create_dashboard


def test_dashboard_and_json_routes(tmp_path: Path) -> None:
    path = tmp_path / "dashboard.sqlite3"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{path.as_posix()}")
    command.upgrade(config, "head")
    engine = create_local_engine(
        AppSettings(database_url=f"sqlite:///{path.as_posix()}")
    )
    factory = session_factory(engine)
    with factory.begin() as session:
        session.add(MarketplaceRecord(id="ozon"))
        scenario = ScenarioRecord(
            name="<script>alert(1)</script>",
            config={},
            enabled=True,
        )
        session.add(scenario)
        session.flush()
        session.add(
            JobRecord(
                scenario_id=scenario.id,
                marketplace_id="ozon",
                due_at=datetime(2026, 12, 12, tzinfo=timezone.utc),
                status="PENDING",
                attempts=0,
            )
        )
    client = TestClient(create_dashboard(factory))
    icon = client.get("/favicon.ico")
    assert icon.status_code == 200 and icon.headers["content-type"] == "image/svg+xml"
    response = client.get("/scenarios")
    assert response.status_code == 200
    assert "&lt;script&gt;" in response.text
    assert "<script>" not in response.text
    assert client.get("/api/scenarios").json()[0]["name"] == "<script>alert(1)</script>"
    assert client.get("/api/jobs").json()[0]["status"] == "PENDING"
    assert client.get("/api/anomalies").json() == []
    assert client.get("/api/history/123").json() == []
    assert client.get("/api/health").json()["live_monitoring"] is False
    engine.dispose()
