import asyncio
import json
from pathlib import Path

import pytest

from app.marketplaces import AdapterStatus
from app.marketplaces.ozon_fixture import OzonFixtureAdapter
from app.scenarios import PriceFilters, SearchSpec

EXAMPLE = Path(__file__).resolve().parents[1] / "config" / "ozon-catalog.example.json"


def browse(adapter, *, mode="query", value="SSD", cursor=None, max_items=50, **filters):
    return asyncio.run(
        adapter.browse(
            search=SearchSpec(mode=mode, value=value, max_items=max_items),
            filters=PriceFilters(**filters),
            cursor=cursor,
        )
    )


def test_query_category_and_provenance():
    adapter = OzonFixtureAdapter.from_json(EXAMPLE.read_text(encoding="utf-8"))
    page = browse(adapter)
    assert page.status == AdapterStatus.OK
    (item,) = page.items
    assert (item.price_minor, item.currency, item.region) == (399950, "RUB", "Москва")
    assert (item.seller_key, item.variant_key) == ("test-seller", "2TB")
    assert item.provenance == {"origin": "synthetic_ozon_fixture", "fixture_page": "1"}
    assert not adapter.capabilities.detail_verification
    assert asyncio.run(adapter.verify_public_detail(item)) is None
    assert (
        browse(adapter, mode="category", value="demo-storage").status
        == AdapterStatus.EMPTY
    )
    assert browse(adapter, value="missing").status == AdapterStatus.UNSUPPORTED
    assert browse(adapter, brands=["example"]).status == AdapterStatus.UNSUPPORTED
    assert browse(adapter, price_min_minor=400000).status == AdapterStatus.EMPTY


@pytest.mark.parametrize(
    "status", ["captcha", "access_restricted", "timeout", "parse_error"]
)
def test_failed_page_is_explicit(status):
    data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    data[0]["pages"].append({"status": status})
    adapter = OzonFixtureAdapter.from_json(json.dumps(data))
    first = browse(adapter)
    assert first.next_cursor is not None
    assert browse(adapter, cursor=first.next_cursor).status == status
    assert browse(adapter, max_items=1).next_cursor is None
    assert browse(adapter, cursor="invalid").status == AdapterStatus.PARSE_ERROR


@pytest.mark.parametrize(("price", "status"), [(None, "ok"), ("broken", "parse_error")])
def test_missing_price_and_invalid_price_are_distinct(price, status):
    data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    data[0]["pages"][0]["items"][0]["price_text"] = price
    page = browse(OzonFixtureAdapter.from_json(json.dumps(data)))
    assert page.status == status
    if price is None:
        assert page.items[0].price_minor is None


def test_filtered_page_keeps_pagination():
    data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    data[0]["pages"].append({"status": "access_restricted"})
    adapter = OzonFixtureAdapter.from_json(json.dumps(data))
    first = browse(adapter, price_min_minor=400000)
    assert first.status == AdapterStatus.OK
    assert not first.items
    assert first.next_cursor is not None
    blocked = browse(adapter, price_min_minor=400000, cursor=first.next_cursor)
    assert blocked.status == AdapterStatus.ACCESS_RESTRICTED
