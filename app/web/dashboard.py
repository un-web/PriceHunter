"""Local read-only FastAPI dashboard for persisted Price Hunter data."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.database.models import (
    AnomalyRecord,
    JobRecord,
    ObservationRecord,
    PriceHistoryRecord,
    ScenarioRecord,
)
from app.web.browser_controls import register_browser_controls
from app.web.editor import TEMPLATES, register_editor, scenario_folders
from app.web.watchlist import register_watchlist


def _scenarios(session: Session) -> list[dict]:
    records = session.scalars(select(ScenarioRecord).order_by(ScenarioRecord.id.desc()))
    return [
        {
            "id": row.id,
            "name": row.name,
            "enabled": row.enabled,
            "folder": row.config.get("folder"),
        }
        for row in records
    ]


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


def _anomalies(session: Session, folder: str | None = None) -> list[dict]:
    query = (
        select(AnomalyRecord, ObservationRecord, PriceHistoryRecord, ScenarioRecord)
        .join(ObservationRecord, ObservationRecord.id == AnomalyRecord.observation_id)
        .outerjoin(
            PriceHistoryRecord,
            PriceHistoryRecord.observation_id == ObservationRecord.id,
        )
        .outerjoin(
            ScenarioRecord,
            ScenarioRecord.id == AnomalyRecord.evidence["scenario_id"].as_integer(),
        )
    )
    if folder is not None:
        query = query.where(ScenarioRecord.config["folder"].as_string() == folder)
    rows = session.execute(query.order_by(AnomalyRecord.id.desc()).limit(100))
    return [
        {
            "id": anomaly.id,
            "method": anomaly.method,
            "deviation_percent": anomaly.deviation_percent,
            "verification_status": anomaly.verification_status,
            "title": obs.title,
            "scenario": scenario.name
            if scenario
            else anomaly.evidence.get("scenario_name"),
            "folder": scenario.config.get("folder")
            if scenario
            else anomaly.evidence.get("folder"),
            "price_minor": price.price_minor if price else None,
            "currency": price.currency if price else None,
        }
        for anomaly, obs, price, scenario in rows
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

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon() -> Response:
        return Response(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
            '<rect width="32" height="32" rx="7" fill="#163d3b"/>'
            '<path d="m6 11 8 8 5-5 7 7m-7 0h7v-7" fill="none" '
            'stroke="white" stroke-width="3"/></svg>',
            media_type="image/svg+xml",
        )

    @app.get("/", response_class=HTMLResponse)
    def home() -> str:
        return TEMPLATES.get_template("dashboard.html").render(
            active="/",
            browser=app.state.browser_manager.snapshot(),
            browser_csrf=app.state.browser_csrf,
            demo_summary=app.state.demo_summary,
        )

    @app.get("/scenarios", response_class=HTMLResponse)
    def scenario_list():
        with factory() as session:
            groups = {}
            for item in _scenarios(session):
                groups.setdefault(item["folder"], []).append(item)
            return TEMPLATES.get_template("scenarios.html").render(
                active="/scenarios", groups=groups
            )

    @app.get("/anomalies", response_class=HTMLResponse)
    def anomaly_list(folder: str | None = Query(default=None, max_length=160)):
        with factory() as session:
            return TEMPLATES.get_template("anomalies.html").render(
                active="/anomalies",
                anomalies=_anomalies(session, folder or None),
                folder=folder,
                folders=scenario_folders(session),
            )

    @app.get("/jobs", response_class=HTMLResponse)
    def job_list():
        with factory() as session:
            return TEMPLATES.get_template("jobs.html").render(
                active="/jobs", jobs=_jobs(session)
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

    register_watchlist(app, factory)
    register_editor(app, factory)
    register_browser_controls(app, factory, data_dir=data_dir, manager=browser_manager)
    return app
