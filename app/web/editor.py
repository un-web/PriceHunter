"""CSRF-protected local scenario editor; changes configuration, never runs jobs."""

import hmac
import secrets
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import parse_qs

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from jinja2 import Environment, FileSystemLoader, select_autoescape
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.database.models import (
    MarketplaceRecord,
    ScenarioMarketplaceRecord,
    ScenarioRecord,
)
from app.scenarios import Marketplace, Scenario

TEMPLATES = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    autoescape=select_autoescape(("html", "xml")),
)
ALLOWED_HOSTS = frozenset({"localhost", "127.0.0.1", "testserver"})


def _minor(text: str) -> int | None:
    if not text.strip():
        return None
    try:
        value = Decimal(text.replace(",", "."))
    except InvalidOperation as error:
        raise ValueError("Цена должна быть числом с точностью до копейки") from error
    minor = value * 100
    if not minor.is_finite() or minor < 0 or minor != minor.to_integral_value():
        raise ValueError(
            "Цена должна быть неотрицательной, максимум две цифры после запятой"
        )
    return int(minor)


def _rubles(minor: int | None) -> str:
    if minor is None:
        return ""
    return f"{Decimal(minor) / 100:.2f}"


TEMPLATES.filters["money"] = _rubles


def scenario_folders(session: Session) -> list[str]:
    folder = ScenarioRecord.config["folder"].as_string()
    return list(
        session.scalars(
            select(folder).where(folder.is_not(None)).distinct().order_by(folder)
        )
    )


def _initial_form(scenario: Scenario | None = None) -> dict:
    if scenario is None:
        return {
            "name": "",
            "folder": "",
            "marketplaces": ["ozon"],
            "mode": "query",
            "value": "",
            "region": "",
            "method": "manual_threshold",
            "target_price": "",
            "threshold_percent": "35",
            "min_price": "",
            "max_price": "",
            "interval_minutes": "360",
            "telegram": True,
            "email": True,
            "enabled": True,
        }
    return {
        "name": scenario.name,
        "folder": scenario.folder or "",
        "marketplaces": [item.value for item in scenario.marketplaces],
        "mode": scenario.search.mode.value,
        "value": scenario.search.value,
        "region": scenario.region or "",
        "method": sorted(scenario.anomaly.methods)[0],
        "target_price": _rubles(scenario.anomaly.target_price_minor),
        "threshold_percent": str(scenario.anomaly.threshold_percent),
        "min_price": _rubles(scenario.filters.price_min_minor),
        "max_price": _rubles(scenario.filters.price_max_minor),
        "interval_minutes": str(scenario.schedule.interval_minutes),
        "telegram": scenario.notifications.telegram,
        "email": scenario.notifications.email,
        "enabled": scenario.enabled,
    }


def _from_fields(
    fields: dict[str, list[str]], existing: dict | None = None
) -> tuple[Scenario, dict]:
    def get(name: str) -> str:
        return fields.get(name, [""])[0]

    values = {
        "name": get("name"),
        "folder": get("folder").strip(),
        "marketplaces": fields.get("marketplaces", []),
        "mode": get("mode"),
        "value": get("value"),
        "region": get("region"),
        "method": get("method"),
        "target_price": get("target_price"),
        "threshold_percent": get("threshold_percent"),
        "min_price": get("min_price"),
        "max_price": get("max_price"),
        "interval_minutes": get("interval_minutes"),
        "telegram": "telegram" in fields,
        "email": "email" in fields,
        "enabled": "enabled" in fields,
    }
    config = {
        "name": values["name"],
        "folder": values["folder"] or None,
        "enabled": values["enabled"],
        "marketplaces": values["marketplaces"],
        "search": {"mode": values["mode"], "value": values["value"]},
        "filters": {
            "currency": "RUB",
            "price_min_minor": _minor(values["min_price"]),
            "price_max_minor": _minor(values["max_price"]),
        },
        "anomaly": {
            "methods": [values["method"]],
            "target_price_minor": (
                _minor(values["target_price"])
                if values["method"] == "manual_threshold"
                else None
            ),
            "threshold_percent": values["threshold_percent"],
        },
        "schedule": {"interval_minutes": values["interval_minutes"]},
        "notifications": {"telegram": values["telegram"], "email": values["email"]},
        "region": values["region"] or None,
    }
    if existing is not None:
        for key in ("search", "filters", "anomaly", "schedule", "notifications"):
            config[key] = {**existing.get(key, {}), **config[key]}
        config["filters"]["currency"] = existing.get("filters", {}).get(
            "currency", "RUB"
        )
        methods = sorted(existing.get("anomaly", {}).get("methods", []))
        if methods and values["method"] == methods[0]:
            config["anomaly"]["methods"] = methods
    return Scenario.model_validate(config), values


async def _read_fields(request: Request, csrf_token: str) -> dict[str, list[str]]:
    host = request.url.hostname
    if host not in ALLOWED_HOSTS:
        raise HTTPException(403, "Local access only")
    origin = request.headers.get("origin")
    if (
        origin is not None
        and origin.rstrip("/")
        != f"{request.url.scheme}://{request.headers.get('host')}"
    ):
        raise HTTPException(403, "Invalid form origin")
    if (
        request.headers.get("content-type", "").split(";")[0]
        != "application/x-www-form-urlencoded"
    ):
        raise HTTPException(415, "Form encoding required")
    content = await request.body()
    if len(content) > 8192:
        raise HTTPException(413, "Form is too large")
    try:
        fields = parse_qs(
            content.decode("utf-8"), keep_blank_values=True, max_num_fields=40
        )
    except (UnicodeError, ValueError):
        raise HTTPException(400, "Invalid form") from None
    supplied = fields.pop("csrf_token", [""])[0]
    if not supplied.isascii() or not hmac.compare_digest(supplied, csrf_token):
        raise HTTPException(403, "Invalid form token")
    return fields


def register_editor(app: FastAPI, factory: sessionmaker[Session]) -> None:
    """Attach local-only editor routes to the existing read-only dashboard."""
    csrf_token = secrets.token_urlsafe(32)

    def form_html(
        fields: dict, *, action: str, heading: str, error: str | None = None
    ) -> str:
        with factory() as session:
            folders = scenario_folders(session)
        return TEMPLATES.get_template("editor.html").render(
            form=fields,
            folders=folders,
            active="/scenarios",
            action=action,
            heading=heading,
            csrf_token=csrf_token,
            marketplaces=[m.value for m in Marketplace],
            error=error,
        )

    @app.get("/scenarios/new", response_class=HTMLResponse)
    def new_scenario(request: Request) -> str:
        if request.url.hostname not in ALLOWED_HOSTS:
            raise HTTPException(403, "Local access only")
        return form_html(
            _initial_form(), action="/scenarios/new", heading="Новый сценарий"
        )

    @app.post("/scenarios/new")
    async def create_scenario(request: Request):
        fields = await _read_fields(request, csrf_token)
        try:
            scenario, _ = _from_fields(fields)
        except (ValidationError, ValueError):
            return HTMLResponse(
                form_html(
                    {
                        **_initial_form(),
                        **{
                            key: item[0]
                            for key, item in fields.items()
                            if key != "marketplaces"
                        },
                        "marketplaces": fields.get("marketplaces", []),
                        "telegram": "telegram" in fields,
                        "email": "email" in fields,
                        "enabled": "enabled" in fields,
                    },
                    action="/scenarios/new",
                    heading="Новый сценарий",
                    error="Проверьте поля и допустимые значения сценария.",
                ),
                status_code=422,
            )
        with factory.begin() as session:
            record = ScenarioRecord(
                name=scenario.name,
                enabled=scenario.enabled,
                config=scenario.model_dump(mode="json"),
            )
            session.add(record)
            session.flush()
            for marketplace in scenario.marketplaces:
                if session.get(MarketplaceRecord, marketplace.value) is None:
                    session.add(MarketplaceRecord(id=marketplace.value))
                    session.flush()
                session.add(
                    ScenarioMarketplaceRecord(
                        scenario_id=record.id, marketplace_id=marketplace.value
                    )
                )
        return RedirectResponse("/scenarios", status_code=303)

    @app.get("/scenarios/{scenario_id}/edit", response_class=HTMLResponse)
    def edit_scenario(scenario_id: int, request: Request) -> str:
        if request.url.hostname not in ALLOWED_HOSTS:
            raise HTTPException(403, "Local access only")
        with factory() as session:
            record = session.get(ScenarioRecord, scenario_id)
            if record is None:
                raise HTTPException(404, "Scenario not found")
            scenario = Scenario.model_validate(record.config)
        return form_html(
            _initial_form(scenario),
            action=f"/scenarios/{scenario_id}/edit",
            heading="Изменить сценарий",
        )

    @app.post("/scenarios/{scenario_id}/edit")
    async def update_scenario(scenario_id: int, request: Request):
        fields = await _read_fields(request, csrf_token)
        with factory() as session:
            existing = session.get(ScenarioRecord, scenario_id)
            if existing is None:
                raise HTTPException(404, "Scenario not found")
        try:
            scenario, _ = _from_fields(fields, existing.config)
        except (ValidationError, ValueError):
            return HTMLResponse(
                form_html(
                    {
                        **_initial_form(),
                        **{
                            key: item[0]
                            for key, item in fields.items()
                            if key != "marketplaces"
                        },
                        "marketplaces": fields.get("marketplaces", []),
                        "telegram": "telegram" in fields,
                        "email": "email" in fields,
                        "enabled": "enabled" in fields,
                    },
                    action=f"/scenarios/{scenario_id}/edit",
                    heading="Изменить сценарий",
                    error="Проверьте поля и допустимые значения сценария.",
                ),
                status_code=422,
            )
        with factory.begin() as session:
            record = session.get(ScenarioRecord, scenario_id)
            record.name = scenario.name
            record.enabled = scenario.enabled
            record.config = scenario.model_dump(mode="json")
            links = list(
                session.scalars(
                    select(ScenarioMarketplaceRecord).where(
                        ScenarioMarketplaceRecord.scenario_id == scenario_id
                    )
                )
            )
            for link in links:
                session.delete(link)
            session.flush()
            for marketplace in scenario.marketplaces:
                if session.get(MarketplaceRecord, marketplace.value) is None:
                    session.add(MarketplaceRecord(id=marketplace.value))
                    session.flush()
                session.add(
                    ScenarioMarketplaceRecord(
                        scenario_id=scenario_id, marketplace_id=marketplace.value
                    )
                )
        return RedirectResponse("/scenarios", status_code=303)
