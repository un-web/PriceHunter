"""Initial Price Hunter schema.

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "marketplaces",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
    )
    op.create_table(
        "scenarios",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "products",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("brand", sa.String(200)),
        sa.Column("model", sa.String(300)),
        sa.Column("attributes", sa.JSON(), nullable=False),
    )
    op.create_table(
        "scenario_marketplaces",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "scenario_id",
            sa.Integer(),
            sa.ForeignKey("scenarios.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "marketplace_id",
            sa.String(32),
            sa.ForeignKey("marketplaces.id"),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "scenario_id", "marketplace_id", name="uq_scenario_marketplace"
        ),
    )
    op.create_table(
        "jobs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "scenario_id", sa.Integer(), sa.ForeignKey("scenarios.id"), nullable=False
        ),
        sa.Column(
            "marketplace_id",
            sa.String(32),
            sa.ForeignKey("marketplaces.id"),
            nullable=False,
        ),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
    )
    op.create_table(
        "runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("status", sa.String(32), nullable=False),
    )
    op.create_table(
        "offers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id")),
        sa.Column(
            "marketplace_id",
            sa.String(32),
            sa.ForeignKey("marketplaces.id"),
            nullable=False,
        ),
        sa.Column("source_id", sa.String(250), nullable=False),
        sa.Column("seller_key", sa.String(250), nullable=False),
        sa.Column("variant_key", sa.String(250), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.UniqueConstraint(
            "marketplace_id",
            "source_id",
            "seller_key",
            "variant_key",
            name="uq_offer_source_variant",
        ),
    )
    op.create_table(
        "observations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("offer_id", sa.Integer(), sa.ForeignKey("offers.id"), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("title", sa.Text()),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("region", sa.String(160)),
        sa.Column("parse_status", sa.String(40), nullable=False),
        sa.Column("provenance", sa.JSON(), nullable=False),
    )
    op.create_table(
        "price_history",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "observation_id",
            sa.Integer(),
            sa.ForeignKey("observations.id"),
            nullable=False,
        ),
        sa.Column("offer_id", sa.Integer(), sa.ForeignKey("offers.id"), nullable=False),
        sa.Column("price_minor", sa.Integer(), nullable=False),
        sa.Column("shipping_minor", sa.Integer()),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("price_condition", sa.String(80), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("region", sa.String(160)),
    )
    op.create_table(
        "anomalies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "observation_id",
            sa.Integer(),
            sa.ForeignKey("observations.id"),
            nullable=False,
        ),
        sa.Column("method", sa.String(64), nullable=False),
        sa.Column("deviation_percent", sa.String(32), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("verification_status", sa.String(32), nullable=False),
    )
    op.create_table(
        "notification_outbox",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "anomaly_id", sa.Integer(), sa.ForeignKey("anomalies.id"), nullable=False
        ),
        sa.Column("channel", sa.String(32), nullable=False),
        sa.Column("idempotency_key", sa.String(250), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.UniqueConstraint("idempotency_key", "channel"),
    )


def downgrade() -> None:
    for name in (
        "notification_outbox",
        "anomalies",
        "price_history",
        "observations",
        "offers",
        "runs",
        "jobs",
        "scenario_marketplaces",
        "products",
        "scenarios",
        "marketplaces",
    ):
        op.drop_table(name)
