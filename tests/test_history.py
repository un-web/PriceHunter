"""SQLite append-only price history contract."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select

from app.database import create_local_engine, session_factory
from app.database.history import append_price, price_window
from app.database.models import (
    MarketplaceRecord,
    ObservationRecord,
    OfferRecord,
    PriceHistoryRecord,
)
from app.settings import AppSettings


@pytest.fixture
def database(tmp_path: Path):
    path = tmp_path / "history.sqlite3"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{path.as_posix()}")
    command.upgrade(config, "head")
    engine = create_local_engine(
        AppSettings(database_url=f"sqlite:///{path.as_posix()}")
    )
    try:
        yield session_factory(engine)
    finally:
        engine.dispose()


def test_append_and_query_by_conditions(database) -> None:
    now = datetime.now(timezone.utc)
    with database.begin() as session:
        session.add(MarketplaceRecord(id="ozon"))
        offer = OfferRecord(
            marketplace_id="ozon",
            source_id="ssd-01",
            seller_key="seller",
            variant_key="2TB",
            url="https://example.test/ssd-01",
        )
        session.add(offer)
        session.flush()
        obs = ObservationRecord(
            offer_id=offer.id,
            source_url=offer.url,
            parse_status="ok",
            observed_at=now,
        )
        session.add(obs)
        session.flush()
        first = append_price(
            session,
            observation_id=obs.id,
            offer_id=offer.id,
            price_minor=100000,
            currency="RUB",
            condition="public",
            observed_at=now,
            region="Москва",
        )
        again = append_price(
            session,
            observation_id=obs.id,
            offer_id=offer.id,
            price_minor=100000,
            currency="RUB",
            condition="public",
            observed_at=now,
            region="Москва",
        )
        assert first.id == again.id
        assert (
            len(
                price_window(
                    session,
                    offer_id=offer.id,
                    currency="RUB",
                    condition="public",
                    region="Москва",
                    start_at=now - timedelta(days=1),
                    end_at=now + timedelta(days=1),
                )
            )
            == 1
        )
        assert not price_window(
            session,
            offer_id=offer.id,
            currency="RUB",
            condition="special_payment",
            region="Москва",
            start_at=now - timedelta(days=1),
            end_at=now + timedelta(days=1),
        )
    with database() as session:
        assert len(session.scalars(select(PriceHistoryRecord)).all()) == 1


def test_rewrite_is_rejected(database) -> None:
    now = datetime.now(timezone.utc)
    with database.begin() as session:
        session.add(MarketplaceRecord(id="ozon"))
        offer = OfferRecord(
            marketplace_id="ozon",
            source_id="ssd-02",
            seller_key="seller",
            variant_key="1TB",
            url="https://example.test/ssd-02",
        )
        session.add(offer)
        session.flush()
        obs = ObservationRecord(
            offer_id=offer.id,
            source_url=offer.url,
            parse_status="ok",
            observed_at=now,
        )
        session.add(obs)
        session.flush()
        fields = dict(
            observation_id=obs.id,
            offer_id=offer.id,
            currency="RUB",
            condition="public",
            observed_at=now,
            region="Москва",
        )
        append_price(session, price_minor=100000, **fields)
        with pytest.raises(ValueError, match="cannot be rewritten"):
            append_price(session, price_minor=90000, **fields)
