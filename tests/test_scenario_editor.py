"""Local scenario creation and editing through protected HTML form."""

import re
from pathlib import Path
from urllib.parse import urlencode

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import create_local_engine, session_factory
from app.database.models import ScenarioMarketplaceRecord, ScenarioRecord
from app.scenarios import Scenario
from app.settings import AppSettings
from app.web import create_dashboard


@pytest.fixture
def local(tmp_path: Path):
    path = tmp_path / "edit.sqlite3"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{path.as_posix()}")
    command.upgrade(config, "head")
    engine = create_local_engine(
        AppSettings(database_url=f"sqlite:///{path.as_posix()}")
    )
    factory = session_factory(engine)
    try:
        yield TestClient(create_dashboard(factory)), factory
    finally:
        engine.dispose()


def token(client: TestClient, path: str) -> str:
    response = client.get(path)
    assert response.status_code == 200
    return re.search(r'name="csrf_token" value="([^"]+)"', response.text).group(1)


def fields(csrf: str) -> list[tuple[str, str]]:
    return [
        ("csrf_token", csrf),
        ("name", "SSD <script>alert(1)</script>"),
        ("marketplaces", "ozon"),
        ("marketplaces", "wildberries"),
        ("folder", " Жёсткие диски "),
        ("mode", "query"),
        ("value", "SSD NVMe"),
        ("region", "Москва"),
        ("method", "manual_threshold"),
        ("target_price", "4599.90"),
        ("threshold_percent", "35"),
        ("interval_minutes", "360"),
        ("telegram", "on"),
        ("enabled", "on"),
    ]


def test_create_edit_and_html_escape(local) -> None:
    client, factory = local
    response = client.post(
        "/scenarios/new",
        content=urlencode(fields(token(client, "/scenarios/new"))),
        headers={"content-type": "application/x-www-form-urlencoded"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    with factory() as session:
        record = session.scalar(select(ScenarioRecord))
        scenario_id = record.id
        config = Scenario.model_validate(record.config)
        assert config.folder == "Жёсткие диски"
        assert config.anomaly.target_price_minor == 459990
        assert config.notifications.telegram and not config.notifications.email
        assert len(list(session.scalars(select(ScenarioMarketplaceRecord)))) == 2

    with factory.begin() as session:
        record = session.get(ScenarioRecord, scenario_id)
        config = Scenario.model_validate(record.config)
        config.filters.exclude_words = ["чехол"]
        config.schedule.priority = "high"
        record.config = config.model_dump(mode="json")

    home = client.get("/scenarios")
    assert "&lt;script&gt;" in home.text
    edit_url = f"/scenarios/{scenario_id}/edit"
    edit_token = token(client, edit_url)
    changed = [
        (key, ("historical_median" if key == "method" else value))
        for key, value in fields(edit_token)
        if key != "target_price"
        and not (key == "marketplaces" and value == "wildberries")
    ]
    edited = client.post(
        edit_url,
        content=urlencode(changed),
        headers={"content-type": "application/x-www-form-urlencoded"},
        follow_redirects=False,
    )
    assert edited.status_code == 303
    with factory() as session:
        record = session.get(ScenarioRecord, scenario_id)
        config = Scenario.model_validate(record.config)
        assert config.filters.exclude_words == ["чехол"]
        assert config.schedule.priority == "high"
        assert config.anomaly.methods == {"historical_median"}
        assert len(list(session.scalars(select(ScenarioMarketplaceRecord)))) == 1


def test_invalid_form_not_saved(local) -> None:
    client, factory = local
    invalid = [
        (key, ("-1" if key == "target_price" else value))
        for key, value in fields(token(client, "/scenarios/new"))
    ]
    result = client.post(
        "/scenarios/new",
        content=urlencode(invalid),
        headers={"content-type": "application/x-www-form-urlencoded"},
    )
    assert result.status_code == 422
    assert "Проверьте поля" in result.text
    with factory() as session:
        assert session.scalar(select(ScenarioRecord)) is None


def test_csrf_and_encoding_restrictions(local) -> None:
    client, factory = local
    assert client.post("/scenarios/new", data={"name": "evil"}).status_code == 403
    assert (
        client.post(
            "/scenarios/new",
            content='{"name":"evil"}',
            headers={"content-type": "application/json"},
        ).status_code
        == 415
    )
    assert client.get("/scenarios/999/edit").status_code == 404
    with factory() as session:
        assert session.scalar(select(ScenarioRecord)) is None
