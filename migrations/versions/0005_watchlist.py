"""Store the operator's catalog watchlist."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_observation_url_offer_time",
        "observations",
        ["source_url", "offer_id", "observed_at"],
    )
    op.create_table(
        "watched_links",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("url", sa.Text(), nullable=False, unique=True),
    )


def downgrade() -> None:
    op.drop_table("watched_links")
    op.drop_index("ix_observation_url_offer_time", table_name="observations")
