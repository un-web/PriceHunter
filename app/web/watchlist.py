"""A local list of links matched against stored catalog offers."""

import secrets

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import AnyHttpUrl, ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session, sessionmaker

from app.database.models import (
    ObservationRecord,
    OfferRecord,
    PriceHistoryRecord,
    WatchedLink,
)
from app.web.editor import TEMPLATES, _read_fields


def register_watchlist(app: FastAPI, factory: sessionmaker[Session]) -> None:
    token = secrets.token_urlsafe(32)

    @app.get("/cart", response_class=HTMLResponse)
    def cart():
        ranked = (
            select(
                WatchedLink.id.label("link_id"),
                ObservationRecord.id.label("observation_id"),
                func.row_number()
                .over(
                    partition_by=(WatchedLink.id, ObservationRecord.offer_id),
                    order_by=(
                        ObservationRecord.observed_at.desc(),
                        ObservationRecord.id.desc(),
                    ),
                )
                .label("position"),
            )
            .join(ObservationRecord, ObservationRecord.source_url == WatchedLink.url)
            .subquery()
        )
        with factory() as session:
            rows = session.execute(
                select(WatchedLink, OfferRecord, ObservationRecord, PriceHistoryRecord)
                .select_from(WatchedLink)
                .outerjoin(
                    ranked,
                    (ranked.c.link_id == WatchedLink.id) & (ranked.c.position == 1),
                )
                .outerjoin(
                    ObservationRecord, ObservationRecord.id == ranked.c.observation_id
                )
                .outerjoin(OfferRecord, OfferRecord.id == ObservationRecord.offer_id)
                .outerjoin(
                    PriceHistoryRecord,
                    PriceHistoryRecord.observation_id == ObservationRecord.id,
                )
                .order_by(WatchedLink.id.desc(), OfferRecord.id)
            ).all()
            suggestions = session.scalars(
                select(OfferRecord.url).distinct().order_by(OfferRecord.url).limit(200)
            ).all()
        return TEMPLATES.get_template("cart.html").render(
            active="/cart", rows=rows, suggestions=suggestions, csrf_token=token
        )

    @app.post("/cart")
    async def add(request: Request):
        fields = await _read_fields(request, token)
        url = fields.get("url", [""])[0].strip().split("#", 1)[0]
        try:
            parsed = AnyHttpUrl(url)
        except ValidationError:
            raise HTTPException(422, "Нужна ссылка HTTPS на карточку товара") from None
        if (
            parsed.scheme != "https"
            or parsed.username
            or parsed.password
            or len(url) > 2048
        ):
            raise HTTPException(
                422, "Нужна ссылка HTTPS на карточку товара без данных входа"
            )
        with factory.begin() as session:
            session.execute(
                insert(WatchedLink)
                .values(url=url)
                .on_conflict_do_nothing(index_elements=["url"])
            )
        return RedirectResponse("/cart", status_code=303)

    @app.post("/cart/{item_id}/remove")
    async def remove(item_id: int, request: Request):
        await _read_fields(request, token)
        with factory.begin() as session:
            session.execute(delete(WatchedLink).where(WatchedLink.id == item_id))
        return RedirectResponse("/cart", status_code=303)
