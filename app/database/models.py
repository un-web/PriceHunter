"""SQLAlchemy domain storage models; money is stored in integer minor units."""

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class MarketplaceRecord(Base):
    __tablename__ = "marketplaces"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class ScenarioRecord(Base):
    __tablename__ = "scenarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    config: Mapped[dict] = mapped_column(JSON, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class ScenarioMarketplaceRecord(Base):
    __tablename__ = "scenario_marketplaces"
    __table_args__ = (
        UniqueConstraint(
            "scenario_id", "marketplace_id", name="uq_scenario_marketplace"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    scenario_id: Mapped[int] = mapped_column(
        ForeignKey("scenarios.id", ondelete="CASCADE"), nullable=False
    )
    marketplace_id: Mapped[str] = mapped_column(
        ForeignKey("marketplaces.id"), nullable=False
    )


class JobRecord(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        Index(
            "uq_job_scenario_marketplace", "scenario_id", "marketplace_id", unique=True
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    scenario_id: Mapped[int] = mapped_column(ForeignKey("scenarios.id"), nullable=False)
    marketplace_id: Mapped[str] = mapped_column(
        ForeignKey("marketplaces.id"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RunRecord(Base):
    __tablename__ = "runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(32), nullable=False)


class ProductRecord(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    brand: Mapped[str | None] = mapped_column(String(200))
    model: Mapped[str | None] = mapped_column(String(300))
    attributes: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class OfferRecord(Base):
    __tablename__ = "offers"
    __table_args__ = (
        UniqueConstraint(
            "marketplace_id",
            "source_id",
            "seller_key",
            "variant_key",
            name="uq_offer_source_variant",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"))
    marketplace_id: Mapped[str] = mapped_column(
        ForeignKey("marketplaces.id"), nullable=False
    )
    source_id: Mapped[str] = mapped_column(String(250), nullable=False)
    seller_key: Mapped[str] = mapped_column(String(250), nullable=False, default="")
    variant_key: Mapped[str] = mapped_column(String(250), nullable=False, default="")
    url: Mapped[str] = mapped_column(Text, nullable=False)


class ObservationRecord(Base):
    __tablename__ = "observations"
    __table_args__ = (
        Index("ix_observation_url_offer_time", "source_url", "offer_id", "observed_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    offer_id: Mapped[int] = mapped_column(ForeignKey("offers.id"), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    title: Mapped[str | None] = mapped_column(Text)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    region: Mapped[str | None] = mapped_column(String(160))
    parse_status: Mapped[str] = mapped_column(String(40), nullable=False)
    provenance: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class PriceHistoryRecord(Base):
    __tablename__ = "price_history"
    __table_args__ = (
        Index("uq_price_history_observation", "observation_id", unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    observation_id: Mapped[int] = mapped_column(
        ForeignKey("observations.id"), nullable=False
    )
    offer_id: Mapped[int] = mapped_column(ForeignKey("offers.id"), nullable=False)
    price_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    shipping_minor: Mapped[int | None] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    price_condition: Mapped[str] = mapped_column(String(80), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    region: Mapped[str | None] = mapped_column(String(160))


class AnomalyRecord(Base):
    __tablename__ = "anomalies"

    id: Mapped[int] = mapped_column(primary_key=True)
    observation_id: Mapped[int] = mapped_column(
        ForeignKey("observations.id"), nullable=False
    )
    method: Mapped[str] = mapped_column(String(64), nullable=False)
    deviation_percent: Mapped[str] = mapped_column(String(32), nullable=False)
    evidence: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unverified"
    )


class NotificationOutboxRecord(Base):
    __tablename__ = "notification_outbox"
    __table_args__ = (UniqueConstraint("idempotency_key", "channel"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    anomaly_id: Mapped[int] = mapped_column(ForeignKey("anomalies.id"), nullable=False)
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(250), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String(80))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WatchedLink(Base):
    __tablename__ = "watched_links"

    id: Mapped[int] = mapped_column(primary_key=True)
    url: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
