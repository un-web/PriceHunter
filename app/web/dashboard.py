"""Local read-only FastAPI dashboard for persisted Price Hunter data."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse
from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.database.models import (
    AnomalyRecord,
    JobRecord,
    PriceHistoryRecord,
    ScenarioRecord,
)
from app.web.browser_controls import register_browser_controls
from app.web.editor import register_editor

TEMPLATES = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    autoescape=select_autoescape(("html", "xml")),
)


def _scenarios(session: Session) -> list[dict]:
    records = session.scalars(
        select(ScenarioRecord).order_by(ScenarioRecord.id.desc()).limit(100)
    )
    return [{"id": row.id, "name": row.name, "enabled": row.enabled} for row in records]


def _jobs(session: Session) -> list[dict]:
    records = session.scalars(
        select(JobRecord).order_by(JobRecord.id.desc()).limit(100)
    )
    return [
        {
            "id": row.id,
            "scenario_id": row.scenario_id,
            "marketplace": row.marketplace_id,
            "status": row.status,
            "due_at": row.due_at.isoformat(),
            "attempts": row.attempts,
        }
        for row in records
    ]


def _anomalies(session: Session) -> list[dict]:
    records = session.scalars(
        select(AnomalyRecord).order_by(AnomalyRecord.id.desc()).limit(100)
    )
    return [
        {
            "id": row.id,
            "method": row.method,
            "deviation_percent": row.deviation_percent,
            "verification_status": row.verification_status,
        }
        for row in records
    ]


def create_dashboard(
    factory: sessionmaker[Session],
    *,
    data_dir: Path = Path("data"),
    browser_manager=None,
) -> FastAPI:
    """Expose local monitoring views and operator controls."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            yield
        finally:
            app.state.browser_manager.close()

    app = FastAPI(title="Price Hunter", version="0.5.0", lifespan=lifespan)

    @app.get("/", response_class=HTMLResponse)
    def home() -> str:
        with factory() as session:
            scenarios = _scenarios(session)
            jobs = _jobs(session)
            anomalies = _anomalies(session)
        return TEMPLATES.get_template("dashboard.html").render(
            scenarios=scenarios,
            jobs=jobs,
            anomalies=anomalies,
            browser=app.state.browser_manager.snapshot(),
            browser_csrf=app.state.browser_csrf,
            demo_summary=app.state.demo_summary,
        )

    @app.get("/api/health")
    def health() -> dict:
        return {
            "application": "ready",
            "marketplace_integration": "not_configured",
            "live_monitoring": False,
        }

    @app.get("/api/scenarios")
    def scenarios() -> list[dict]:
        with factory() as session:
            return _scenarios(session)

    @app.get("/api/jobs")
    def jobs() -> list[dict]:
        with factory() as session:
            return _jobs(session)

    @app.get("/api/anomalies")
    def anomalies() -> list[dict]:
        with factory() as session:
            return _anomalies(session)

    @app.get("/api/history/{offer_id}")
    def history(
        offer_id: int,
        limit: int = Query(default=100, ge=1, le=500),
    ) -> list[dict]:
        if offer_id < 1:
            raise HTTPException(status_code=400, detail="invalid offer ID")
        with factory() as session:
            records = session.scalars(
                select(PriceHistoryRecord)
                .where(PriceHistoryRecord.offer_id == offer_id)
                .order_by(PriceHistoryRecord.observed_at.desc())
                .limit(limit)
            )
            return [
                {
                    "price_minor": row.price_minor,
                    "currency": row.currency,
                    "condition": row.price_condition,
                    "region": row.region,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in records
            ]

    register_editor(app, factory)
    register_browser_controls(app, factory, data_dir=data_dir, manager=browser_manager)
    return app
