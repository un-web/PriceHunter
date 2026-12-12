"""Enforce immutable one-price-per-observation history.

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "uq_price_history_observation",
        "price_history",
        ["observation_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_price_history_observation", table_name="price_history")
