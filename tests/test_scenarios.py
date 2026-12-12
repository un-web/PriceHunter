"""Offline contract tests for user-configurable scenarios."""

import pytest
from pydantic import ValidationError

from app.scenarios import Scenario


def example() -> dict:
    return {
        "name": "  NVMe SSD 2 ТБ  ",
        "marketplaces": ["ozon", "wildberries"],
        "search": {"mode": "query", "value": "SSD NVMe 2 ТБ", "max_items": 50},
        "filters": {
            "currency": "RUB",
            "price_min_minor": 100000,
            "price_max_minor": 1500000,
            "exclude_words": ["корпус", "переходник"],
        },
        "anomaly": {
            "methods": ["manual_threshold", "historical_median"],
            "target_price_minor": 400000,
            "threshold_percent": 35,
        },
        "schedule": {"interval_minutes": 360, "priority": "high"},
        "notifications": {"telegram": True, "email": True},
        "region": "Москва",
    }


def test_round_trip_json() -> None:
    scenario = Scenario.model_validate(example())
    recovered = Scenario.model_validate_json(scenario.model_dump_json())
    assert recovered == scenario
    assert scenario.name == "NVMe SSD 2 ТБ"
    assert scenario.filters.price_max_minor == 1500000
    assert scenario.notifications.telegram and scenario.notifications.email


def test_defaults_and_category_mode() -> None:
    data = example()
    data["search"] = {"mode": "category", "value": "Электроника"}
    data["anomaly"] = {"methods": ["historical_median"]}
    data.pop("filters")
    scenario = Scenario.model_validate(data)
    assert scenario.anomaly.threshold_percent == 35
    assert scenario.search.max_items == 50


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("search", {"mode": "invalid", "value": "ssd"}),
        ("search", {"mode": "query", "value": ""}),
        ("search", {"mode": "query", "value": "ssd", "max_items": 0}),
        ("schedule", {"interval_minutes": 0}),
        ("schedule", {"interval_minutes": 10081}),
        ("filters", {"price_min_minor": 200, "price_max_minor": 100}),
        ("filters", {"currency": "RUB", "price_max_minor": -10}),
        ("anomaly", {"methods": ["manual_threshold"]}),
        ("anomaly", {"methods": ["historical_median"], "threshold_percent": 0}),
        ("marketplaces", []),
        ("marketplaces", ["ozon", "ozon"]),
        ("marketplaces", ["unknown"]),
    ],
)
def test_invalid_cases(field: str, value: object) -> None:
    data = example()
    data[field] = value
    with pytest.raises(ValidationError):
        Scenario.model_validate(data)


def test_unknown_fields_rejected() -> None:
    data = example()
    data["secret_extra"] = "not accepted"
    with pytest.raises(ValidationError):
        Scenario.model_validate(data)


def test_threshold_configurable() -> None:
    data = example()
    data["anomaly"]["threshold_percent"] = 48
    assert Scenario.model_validate(data).anomaly.threshold_percent == 48


def test_no_mutable_default_sharing() -> None:
    data = example()
    data["anomaly"] = {"methods": ["historical_median"]}
    left = Scenario.model_validate(data)
    right = Scenario.model_validate(data)
    left.filters.exclude_words.append("adapter")
    assert "adapter" not in right.filters.exclude_words
