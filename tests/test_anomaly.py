"""Pure offline tests for conservative anomaly signals."""

from decimal import Decimal

import pytest

from app.analytics import AnomalyStatus, analyze_price


def test_manual_threshold_is_configurable() -> None:
    result = analyze_price(
        method="manual_threshold",
        current_minor=400000,
        target_price_minor=500000,
        threshold_percent=75,
    )
    assert result.status == AnomalyStatus.CANDIDATE
    assert result.reason.startswith("manual")
    assert result.deviation_percent == Decimal(20)


def test_historical_median_detects_drop() -> None:
    result = analyze_price(
        method="historical_median",
        current_minor=300000,
        reference_samples_minor=(500000, 490000, 510000, 500000, 520000),
    )
    assert result.status == AnomalyStatus.CANDIDATE
    assert result.sample_count == 5
    assert result.deviation_percent == Decimal(40)


def test_cold_start_does_not_invent_baseline() -> None:
    result = analyze_price(
        method="historical_median",
        current_minor=100,
        reference_samples_minor=(1000, 1000),
    )
    assert result.status == AnomalyStatus.INSUFFICIENT_DATA
    assert result.reference_minor is None


def test_no_false_positive_when_price_is_typical() -> None:
    result = analyze_price(
        method="category_statistics",
        current_minor=95000,
        reference_samples_minor=(100000, 99000, 101000, 98000, 102000),
    )
    assert result.status == AnomalyStatus.NOT_ANOMALOUS


def test_statistical_anomaly() -> None:
    result = analyze_price(
        method="category_statistics",
        current_minor=50000,
        reference_samples_minor=(100000, 99000, 101000, 98000, 102000),
    )
    assert result.status == AnomalyStatus.CANDIDATE


def test_cross_market_unavailable_in_this_milestone() -> None:
    result = analyze_price(method="cross_market", current_minor=2000)
    assert result.status == AnomalyStatus.UNSUPPORTED


@pytest.mark.parametrize(
    "kwargs",
    [
        {"current_minor": -1},
        {"threshold_percent": 0},
        {"reference_samples_minor": (0, 2, 3)},
        {"min_samples": 1},
    ],
)
def test_invalid_inputs(kwargs: dict) -> None:
    with pytest.raises(ValueError):
        analyze_price(method="historical_median", **({"current_minor": 100} | kwargs))
