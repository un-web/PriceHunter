"""Add priority, lease and uniqueness to recurring jobs.

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "jobs", sa.Column("priority", sa.Integer(), nullable=False, server_default="0")
    )
    op.add_column(
        "jobs", sa.Column("lease_expires_at", sa.DateTime(timezone=True))
    )
    op.create_index(
        "uq_job_scenario_marketplace",
        "jobs",
        ["scenario_id", "marketplace_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_job_scenario_marketplace", table_name="jobs")
    op.drop_column("jobs", "lease_expires_at")
    op.drop_column("jobs", "priority")
