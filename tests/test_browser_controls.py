"""Local visible browser session controls and synthetic-check integration tests."""

import re
from datetime import datetime, timezone
from pathlib import Path
from threading import Event
from urllib.parse import urlencode

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.browser.session_manager import BrowserSessionManager
from app.database import create_local_engine, session_factory
from app.database.models import NotificationOutboxRecord, ScenarioRecord
from app.scenarios import Scenario
from app.settings import AppSettings
from app.web import create_dashboard


class FakeLauncher:
    def __init__(self) -> None:
        self.ready = Event()
        self.profiles: list[Path] = []

    def run(self, profile_dir: Path, stop: Event, ready) -> None:
        self.profiles.append(profile_dir)
        ready()
        self.ready.set()
        stop.wait(timeout=5)


@pytest.fixture
def local(tmp_path: Path):
    path = tmp_path / "web.sqlite3"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{path.as_posix()}")
    command.upgrade(config, "head")
    engine = create_local_engine(
        AppSettings(database_url=f"sqlite:///{path.as_posix()}")
    )
    launcher = FakeLauncher()
    manager = BrowserSessionManager(tmp_path, launcher)
    factory = session_factory(engine)
    client = TestClient(
        create_dashboard(factory, data_dir=tmp_path, browser_manager=manager)
    )
    try:
        yield client, manager, launcher, factory
    finally:
        manager.close()
        engine.dispose()


def csrf(client: TestClient) -> str:
    html = client.get("/").text
    match = re.search(r'name="browser_csrf" value="([^"]+)"', html)
    assert match is not None
    return match.group(1)


def post(client: TestClient, endpoint: str, data: dict) -> int:
    result = client.post(
        endpoint,
        content=urlencode(data),
        headers={"content-type": "application/x-www-form-urlencoded"},
        follow_redirects=False,
    )
    return result.status_code


def test_browser_lifecycle_and_dedicated_profile(local) -> None:
    client, manager, launcher, _ = local
    assert client.get("/api/browser").json()["state"] == "idle"
    token = csrf(client)
    assert (
        post(client, "/browser/start", {"browser_csrf": token, "marketplace": "ozon"})
        == 303
    )
    assert launcher.ready.wait(timeout=2)
    assert manager.snapshot().state == "running"
    assert client.get("/api/browser").json()["authenticated"] == "unknown"
    assert launcher.profiles == [manager._data_dir / "browser_profiles" / "ozon"]
    assert (
        post(
            client,
            "/browser/start",
            {"browser_csrf": token, "marketplace": "wildberries"},
        )
        == 409
    )
    assert post(client, "/browser/stop", {"browser_csrf": token}) == 303
    assert manager.snapshot().state == "idle"


def test_invalid_requests_do_not_start_browser(local) -> None:
    client, manager, launcher, _ = local
    assert (
        post(
            client,
            "/browser/start",
            {"browser_csrf": "wrong", "marketplace": "ozon"},
        )
        == 403
    )
    assert (
        post(
            client,
            "/browser/start",
            {"browser_csrf": csrf(client), "marketplace": "fake"},
        )
        == 422
    )
    response = client.post(
        "/browser/start",
        content=urlencode({"browser_csrf": csrf(client), "marketplace": "ozon"}),
        headers={
            "content-type": "application/x-www-form-urlencoded",
            "origin": "https://evil.example",
        },
    )
    assert response.status_code == 403
    assert manager.snapshot().state == "idle"
    assert not launcher.profiles


def test_demo_check_writes_unverified_only(local) -> None:
    client, _, launcher, factory = local
    scenario = Scenario.model_validate(
        {
            "name": "Demo SSD",
            "marketplaces": ["ozon"],
            "search": {"mode": "query", "value": "SSD"},
            "anomaly": {
                "methods": ["manual_threshold"],
                "target_price_minor": 500000,
            },
            "region": "Москва",
        }
    )
    with factory.begin() as session:
        session.add(
            ScenarioRecord(
                name=scenario.name,
                enabled=True,
                config=scenario.model_dump(mode="json"),
                created_at=datetime.now(timezone.utc),
            )
        )
    assert post(client, "/checks/demo", {"browser_csrf": csrf(client)}) == 303
    html = client.get("/").text
    assert "наблюдений: 1" in html
    with factory() as session:
        assert (
            session.scalar(select(func.count()).select_from(NotificationOutboxRecord))
            == 2
        )
    assert not launcher.profiles


def test_browser_backend_errors_are_sanitized(tmp_path: Path) -> None:
    class BrokenLauncher:
        def run(self, profile_dir, stop, ready) -> None:
            raise OSError("private path /secret/profile should not be exposed")

    from app.scenarios import Marketplace

    manager = BrowserSessionManager(tmp_path, BrokenLauncher())
    manager.start(Marketplace.OZON)
    thread = manager._thread
    assert thread is not None
    thread.join(timeout=2)
    snapshot = manager.snapshot()
    assert snapshot.state == "error"
    assert "/secret/profile" not in snapshot.error


def test_cart_without_scenarios(local) -> None:
    client, _, _, _ = local
    url = "https://example.test/pricehunter-demo-ssd"
    cart = client.get("/cart").text
    token = re.search(r'name="csrf_token" value="([^"]+)"', cart).group(1)
    assert post(client, "/cart", {"url": url}) == 403
    assert (
        post(client, "/cart", {"csrf_token": token, "url": "javascript:alert(1)"})
        == 422
    )
    for _ in range(2):
        assert post(client, "/cart", {"csrf_token": token, "url": url}) == 303
    assert "Наблюдений по этой ссылке пока нет" in client.get("/cart").text
    assert post(client, "/checks/demo", {"browser_csrf": csrf(client)}) == 303
    cart = client.get("/cart").text
    assert "RUB" in cart and "synthetic-seller" in cart and "UTC" in cart
    assert cart.count("Убрать из корзины") == 1
    assert post(client, "/cart/1/remove", {"csrf_token": token}) == 303
    assert "Корзина пуста" in client.get("/cart").text
    assert client.get("/api/history/1").json()


def test_folder_combines_scenario_findings(local) -> None:
    client, _, _, factory = local
    with factory.begin() as session:
        for folder, name in [
            ("Диски", "6 ТБ"),
            ("Диски", "8 ТБ"),
            ("Прочее", "Другой поиск"),
        ]:
            scenario = Scenario.model_validate(
                {
                    "name": name,
                    "folder": folder,
                    "marketplaces": ["ozon"],
                    "search": {"mode": "query", "value": name},
                    "anomaly": {
                        "methods": ["manual_threshold"],
                        "target_price_minor": 500000,
                    },
                }
            )
            session.add(
                ScenarioRecord(name=name, config=scenario.model_dump(mode="json"))
            )
    assert post(client, "/checks/demo", {"browser_csrf": csrf(client)}) == 303
    view = client.get("/anomalies", params={"folder": "Диски"}).text
    assert "6 ТБ" in view and "8 ТБ" in view and "Другой поиск" not in view
    assert "RUB" in view
    assert len(client.get("/api/anomalies").json()) == 3
