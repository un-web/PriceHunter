"""Local-only browser and demo-check controls for the FastAPI dashboard."""

import hmac
import secrets
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from urllib.parse import parse_qs

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session, sessionmaker

from app.browser.session_manager import BrowserSessionManager
from app.marketplaces import FakeMarketplaceAdapter, PublicListing
from app.scenarios import Marketplace
from app.worker import run_once

LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "testserver"})


def _require_local(request: Request) -> None:
    if request.url.hostname not in LOCAL_HOSTS:
        raise HTTPException(403, "Local access only")
    origin = request.headers.get("origin")
    if origin is not None and origin.rstrip("/") != (
        f"{request.url.scheme}://{request.headers.get('host')}"
    ):
        raise HTTPException(403, "Invalid form origin")


async def _form(request: Request, token: str) -> dict[str, list[str]]:
    _require_local(request)
    if (
        request.headers.get("content-type", "").split(";")[0]
        != "application/x-www-form-urlencoded"
    ):
        raise HTTPException(415, "Form encoding required")
    content = await request.body()
    if len(content) > 1024:
        raise HTTPException(413, "Form too large")
    try:
        fields = parse_qs(
            content.decode("utf-8"), keep_blank_values=True, max_num_fields=10
        )
    except (UnicodeError, ValueError):
        raise HTTPException(400, "Invalid form") from None
    submitted = fields.pop("browser_csrf", [""])[0]
    if not hmac.compare_digest(token, submitted):
        raise HTTPException(403, "Invalid form token")
    return fields


def _demo_adapters() -> dict[str, FakeMarketplaceAdapter]:
    """Synthetic catalog only; never reads marketplace sessions or websites."""
    return {
        marketplace.value: FakeMarketplaceAdapter(
            marketplace=marketplace,
            listings=(
                PublicListing(
                    source_id="PRICEHUNTER-DEMO-SSD-2TB",
                    url="https://example.test/pricehunter-demo-ssd",
                    title="ТЕСТОВЫЙ ТОВАР — SSD NVMe 2 ТБ",
                    price_minor=399900,
                    currency="RUB",
                    seller_key="synthetic-seller",
                    variant_key="2TB",
                    region="Москва",
                    provenance={"source": "synthetic_fixture"},
                ),
            ),
        )
        for marketplace in Marketplace
    }


def register_browser_controls(
    app: FastAPI,
    factory: sessionmaker[Session],
    *,
    data_dir: Path,
    manager: BrowserSessionManager | None = None,
) -> None:
    """Attach operator session controls; demo checks are explicitly offline."""
    session_manager = manager or BrowserSessionManager(data_dir)
    token = secrets.token_urlsafe(32)
    check_guard = Lock()
    app.state.browser_manager = session_manager
    app.state.browser_csrf = token
    app.state.demo_summary = None
    app.add_event_handler("shutdown", session_manager.close)

    @app.get("/api/browser")
    def browser_status(request: Request) -> dict:
        _require_local(request)
        status = session_manager.snapshot()
        return {
            "state": status.state,
            "marketplace": status.marketplace,
            "error": status.error,
            "authenticated": "unknown",
        }

    @app.post("/browser/start")
    async def browser_start(request: Request) -> RedirectResponse:
        values = await _form(request, token)
        try:
            marketplace = Marketplace(values.get("marketplace", [""])[0])
            session_manager.start(marketplace)
        except ValueError:
            raise HTTPException(422, "Unknown marketplace") from None
        except RuntimeError:
            raise HTTPException(409, "Browser already active") from None
        return RedirectResponse("/", status_code=303)

    @app.post("/browser/stop")
    async def browser_stop(request: Request) -> RedirectResponse:
        await _form(request, token)
        session_manager.stop()
        return RedirectResponse("/", status_code=303)

    @app.post("/checks/demo")
    async def demo_check(request: Request) -> RedirectResponse:
        await _form(request, token)
        if not check_guard.acquire(blocking=False):
            raise HTTPException(409, "Another demo check is running")
        try:
            summary = await run_once(
                factory,
                _demo_adapters(),
                now=datetime.now(timezone.utc),
                max_jobs=5,
                max_pages=3,
            )
            app.state.demo_summary = {
                "claimed": summary.claimed,
                "completed": summary.completed,
                "observations": summary.observations,
                "candidates": summary.candidates,
                "queued": summary.queued,
                "source": "synthetic fixtures only",
            }
        finally:
            check_guard.release()
        return RedirectResponse("/", status_code=303)
