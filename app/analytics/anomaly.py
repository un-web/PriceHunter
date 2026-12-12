"""Explainable, conservative anomaly signals using integer minor currency units."""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum


class AnomalyStatus(StrEnum):
    CANDIDATE = "candidate"
    NOT_ANOMALOUS = "not_anomalous"
    INSUFFICIENT_DATA = "insufficient_data"
    UNSUPPORTED = "unsupported"


@dataclass(frozen=True)
class AnomalyDecision:
    status: AnomalyStatus
    method: str
    current_minor: int
    reference_minor: Decimal | None
    deviation_percent: Decimal | None
    sample_count: int
    reason: str


def _median(values: tuple[int, ...] | list[Decimal]) -> Decimal:
    ordered = sorted(Decimal(value) for value in values)
    center = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[center]
    return (ordered[center - 1] + ordered[center]) / 2


def _deviation(reference: Decimal, current: int) -> Decimal:
    if reference <= 0:
        raise ValueError("reference price must be positive")
    return ((reference - Decimal(current)) / reference) * Decimal(100)


def analyze_price(
    *,
    method: str,
    current_minor: int,
    threshold_percent: int = 35,
    reference_samples_minor: tuple[int, ...] = (),
    target_price_minor: int | None = None,
    min_samples: int = 5,
) -> AnomalyDecision:
    """Compare a candidate only with caller-supplied comparable observations.

    Callers are responsible for restricting samples to the same model/variant,
    currency, region and price conditions and excluding the current observation.
    """
    if current_minor < 0:
        raise ValueError("current_minor must not be negative")
    if not 1 <= threshold_percent <= 99:
        raise ValueError("threshold_percent must be within 1..99")
    if min_samples < 3:
        raise ValueError("min_samples must be at least 3")
    if any(value <= 0 for value in reference_samples_minor):
        raise ValueError("reference samples must be positive prices")

    if method == "manual_threshold":
        if target_price_minor is None or target_price_minor <= 0:
            raise ValueError("manual_threshold requires a positive target price")
        reference = Decimal(target_price_minor)
        deviation = _deviation(reference, current_minor)
        return AnomalyDecision(
            status=(
                AnomalyStatus.CANDIDATE
                if current_minor <= target_price_minor
                else AnomalyStatus.NOT_ANOMALOUS
            ),
            method=method,
            current_minor=current_minor,
            reference_minor=reference,
            deviation_percent=deviation,
            sample_count=0,
            reason="manual target price, not inferred market discount",
        )

    if method not in ("historical_median", "category_statistics"):
        return AnomalyDecision(
            AnomalyStatus.UNSUPPORTED,
            method,
            current_minor,
            None,
            None,
            len(reference_samples_minor),
            "unsupported or unavailable comparison method",
        )

    sample_count = len(reference_samples_minor)
    if sample_count < min_samples:
        return AnomalyDecision(
            AnomalyStatus.INSUFFICIENT_DATA,
            method,
            current_minor,
            None,
            None,
            sample_count,
            "not enough comparable baseline observations",
        )

    reference = _median(reference_samples_minor)
    deviation = _deviation(reference, current_minor)

    if method == "category_statistics":
        # Conservative dispersion check for genuinely comparable SKU groups.
        deviations = [abs(Decimal(value) - reference) for value in reference_samples_minor]
        mad = _median(deviations)
        is_outlier = Decimal(current_minor) < reference - 3 * mad
    else:
        is_outlier = True

    candidate = deviation >= Decimal(threshold_percent) and is_outlier
    return AnomalyDecision(
        status=(
            AnomalyStatus.CANDIDATE
            if candidate
            else AnomalyStatus.NOT_ANOMALOUS
        ),
        method=method,
        current_minor=current_minor,
        reference_minor=reference,
        deviation_percent=deviation,
        sample_count=sample_count,
        reason=(
            "candidate requires independent offer verification"
            if candidate
            else "price does not satisfy all anomaly conditions"
        ),
    )
