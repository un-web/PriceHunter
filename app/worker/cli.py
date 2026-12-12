"""Offline one-shot worker CLI. No marketplace requests or message delivery."""

import argparse
import asyncio
import json
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path

from alembic import command
from alembic.config import Config

from app.database import create_local_engine, session_factory
from app.marketplaces import FakeMarketplaceAdapter, MarketplaceAdapter, PublicListing
from app.marketplaces.ozon_fixture import OzonFixtureAdapter
from app.scenarios import Marketplace
from app.settings import SettingsError, load_settings
from app.worker.runner import run_once


def _fixtures(path: Path) -> dict[str, FakeMarketplaceAdapter]:
    """Accept an explicitly supplied local JSON fixture; never a URL."""
    items = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(items, list) or len(items) > 500:
        raise ValueError("fixtures must be a JSON list of up to 500 items")
    by_marketplace: dict[str, list[PublicListing]] = {}
    for value in items:
        if not isinstance(value, dict):
            raise ValueError("fixture entries must be objects")
        marketplace = Marketplace(value["marketplace"])
        listing = PublicListing(
            source_id=str(value["source_id"]),
            url=str(value["url"]),
            title=str(value["title"]),
            price_minor=value.get("price_minor"),
            currency=str(value.get("currency", "RUB")),
            seller_key=str(value.get("seller_key", "")),
            variant_key=str(value.get("variant_key", "")),
            region=value.get("region"),
        )
        by_marketplace.setdefault(marketplace.value, []).append(listing)
    return {
        name: FakeMarketplaceAdapter(
            marketplace=Marketplace(name), listings=tuple(listings)
        )
        for name, listings in by_marketplace.items()
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Price Hunter offline fixture worker")
    parser.add_argument("--once", action="store_true", required=True)
    fixture_input = parser.add_mutually_exclusive_group(required=True)
    fixture_input.add_argument("--fixtures", type=Path)
    fixture_input.add_argument("--ozon-fixtures", type=Path)
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--max-jobs", type=int, default=20)
    args = parser.parse_args()
    fixture_path = args.ozon_fixtures or args.fixtures
    if not fixture_path.is_file():
        parser.error("fixtures must be an existing local JSON file")
    try:
        settings = load_settings(env_file=args.env_file)
        adapters: Mapping[str, MarketplaceAdapter]
        if args.ozon_fixtures is not None:
            adapters = {
                Marketplace.OZON.value: OzonFixtureAdapter.from_json(
                    fixture_path.read_text(encoding="utf-8")
                )
            }
        else:
            adapters = _fixtures(fixture_path)
        if not adapters:
            parser.error("fixture list must contain at least one marketplace")
        engine = create_local_engine(settings)
        config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
        config.set_main_option("sqlalchemy.url", settings.database_url)
        command.upgrade(config, "head")
        result = asyncio.run(
            run_once(
                session_factory(engine),
                adapters,
                now=datetime.now(timezone.utc),
                max_jobs=args.max_jobs,
            )
        )
        print(json.dumps(result.__dict__, ensure_ascii=False))
    except (SettingsError, ValueError, KeyError, TypeError, OSError):
        parser.error("invalid configuration or fixture data")
    finally:
        if "engine" in locals():
            engine.dispose()


if __name__ == "__main__":
    main()
