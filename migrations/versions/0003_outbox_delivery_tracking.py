"""Add outbox delivery bookkeeping.

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "notification_outbox",
        sa.Column("next_attempt_at", sa.DateTime(timezone=True)),
    )
    op.add_column(
        "notification_outbox",
        sa.Column("last_error", sa.String(80)),
    )
    op.add_column(
        "notification_outbox",
        sa.Column("sent_at", sa.DateTime(timezone=True)),
    )


def downgrade() -> None:
    op.drop_column("notification_outbox", "sent_at")
    op.drop_column("notification_outbox", "last_error")
    op.drop_column("notification_outbox", "next_attempt_at")
