"""Pydantic schema for manually configured monitoring scenarios.

Amounts use integer minor currency units, not floating-point money.
This module is pure domain validation: it does not access marketplaces.
"""

from datetime import timedelta
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Term = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]


class StrictModel(BaseModel):
    """Reject unknown fields rather than silently ignoring scenario mistakes."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class Marketplace(StrEnum):
    OZON = "ozon"
    WILDBERRIES = "wildberries"
    YANDEX_MARKET = "yandex_market"
    MEGAMARKET = "megamarket"
    ALIEXPRESS = "aliexpress"


class SearchMode(StrEnum):
    QUERY = "query"
    CATEGORY = "category"


class SearchSpec(StrictModel):
    mode: SearchMode
    value: Name
    sort: Literal["relevance", "price_ascending", "price_descending", "rating"] = (
        "relevance"
    )
    max_items: int = Field(default=50, ge=1, le=500)


class PriceFilters(StrictModel):
    """Catalog-level filters; adapters must report unsupported capabilities."""

    currency: Currency = "RUB"
    price_min_minor: int | None = Field(default=None, ge=0)
    price_max_minor: int | None = Field(default=None, gt=0)
    brands: list[Term] = Field(default_factory=list, max_length=50)
    exclude_words: list[Term] = Field(default_factory=list, max_length=100)
    rating_min: float | None = Field(default=None, ge=0, le=5)
    reviews_min: int | None = Field(default=None, ge=0)
    attributes: dict[Name, Name] = Field(default_factory=dict)

    @model_validator(mode="after")
    def check_price_range(self) -> "PriceFilters":
        if (
            self.price_min_minor is not None
            and self.price_max_minor is not None
            and self.price_min_minor > self.price_max_minor
        ):
            raise ValueError("price_min_minor must not exceed price_max_minor")
        return self


class AnomalyRules(StrictModel):
    methods: set[
        Literal[
            "manual_threshold",
            "historical_median",
            "category_statistics",
            "cross_market",
        ]
    ] = Field(
        default_factory=lambda: {"manual_threshold"}
    )
    threshold_percent: int = Field(default=35, ge=1, le=99)
    target_price_minor: int | None = Field(default=None, gt=0)
    history_days: int = Field(default=30, ge=1, le=365)

    @model_validator(mode="after")
    def check_threshold_target(self) -> "AnomalyRules":
        if "manual_threshold" in self.methods and self.target_price_minor is None:
            raise ValueError(
                "target_price_minor is required for manual_threshold method"
            )
        if not self.methods:
            raise ValueError("at least one anomaly method is required")
        return self


class Schedule(StrictModel):
    interval_minutes: int = Field(default=360, ge=15, le=10080)
    priority: Literal["low", "normal", "high"] = "normal"
    enabled: bool = True

    @property
    def interval(self) -> timedelta:
        return timedelta(minutes=self.interval_minutes)


class NotificationPreferences(StrictModel):
    telegram: bool = True
    email: bool = True
    repeat_drop_percent: int = Field(default=5, ge=1, le=99)


class Scenario(StrictModel):
    name: Name
    enabled: bool = True
    marketplaces: list[Marketplace] = Field(min_length=1, max_length=5)
    search: SearchSpec
    filters: PriceFilters = Field(default_factory=PriceFilters)
    anomaly: AnomalyRules = Field(
        default_factory=lambda: AnomalyRules(
            methods={"historical_median"}, threshold_percent=35
        )
    )
    schedule: Schedule = Field(default_factory=Schedule)
    notifications: NotificationPreferences = Field(
        default_factory=NotificationPreferences
    )
    region: Name | None = None

    @field_validator("marketplaces")
    @classmethod
    def unique_marketplaces(cls, values: list[Marketplace]) -> list[Marketplace]:
        if len(set(values)) != len(values):
            raise ValueError("marketplaces must be unique")
        return values

    @model_validator(mode="after")
    def check_matching_currency(self) -> "Scenario":
        # Explicit thresholds are in the same minor units as filter currency.
        # Full cross-currency comparison needs conversion rules in a later milestone.
        if (
            self.anomaly.target_price_minor is not None
            and self.filters.price_min_minor is not None
            and self.anomaly.target_price_minor < self.filters.price_min_minor
        ):
            raise ValueError(
                "target_price_minor must not be below price_min_minor"
            )
        return self
