"""Offline SQLite and Alembic migration contract."""

from datetime import datetime, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError

from app.database import create_local_engine, session_factory
from app.database.models import (
    MarketplaceRecord,
    ObservationRecord,
    OfferRecord,
    PriceHistoryRecord,
    ProductRecord,
)
from app.settings import AppSettings


def migrate(path: Path) -> None:
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{path.as_posix()}")
    command.upgrade(config, "head")


def test_fresh_migration_and_recreation(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "pricehunter.sqlite3"
    path.parent.mkdir(parents=True)
    migrate(path)
    engine = create_local_engine(
        AppSettings(database_url=f"sqlite:///{path.as_posix()}")
    )
    names = set(inspect(engine).get_table_names())
    assert {"marketplaces", "scenarios", "offers", "price_history"} <= names
    assert "notification_outbox" in names
    engine.dispose()

    path.unlink()
    migrate(path)
    assert path.exists()


def test_product_offer_variant_and_price_history(tmp_path: Path) -> None:
    path = tmp_path / "db.sqlite3"
    migrate(path)
    engine = create_local_engine(
        AppSettings(database_url=f"sqlite:///{path.as_posix()}")
    )
    factory = session_factory(engine)
    observed = datetime.now(timezone.utc)
    with factory.begin() as session:
        session.add(MarketplaceRecord(id="ozon"))
        product = ProductRecord(brand="example", model="model 2T")
        session.add(product)
        session.flush()
        offer = OfferRecord(
            product_id=product.id,
            marketplace_id="ozon",
            source_id="123",
            seller_key="seller",
            variant_key="2TB",
            url="https://example.test/123",
        )
        session.add(offer)
        session.flush()
        obs = ObservationRecord(
            offer_id=offer.id,
            source_url=offer.url,
            parse_status="ok",
            observed_at=observed,
        )
        session.add(obs)
        session.flush()
        session.add(
            PriceHistoryRecord(
                observation_id=obs.id,
                offer_id=offer.id,
                price_minor=199900,
                currency="RUB",
                price_condition="public",
                observed_at=observed,
            )
        )
    with factory() as session:
        prices = session.scalars(select(PriceHistoryRecord)).all()
        assert len(prices) == 1
        assert prices[0].price_minor == 199900
    engine.dispose()


def test_foreign_keys_enforced(tmp_path: Path) -> None:
    path = tmp_path / "db.sqlite3"
    migrate(path)
    engine = create_local_engine(
        AppSettings(database_url=f"sqlite:///{path.as_posix()}")
    )
    with pytest.raises(IntegrityError), session_factory(engine).begin() as session:
        session.add(
            OfferRecord(
                marketplace_id="missing",
                source_id="1",
                seller_key="",
                variant_key="",
                url="https://example.test",
            )
        )
    engine.dispose()
