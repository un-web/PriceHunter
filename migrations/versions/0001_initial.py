"""Create Price Hunter initial domain tables.

Revision ID: 0001
Revises:
"""

from alembic import op

from app.database.models import Base

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # First baseline only: schema is materialized from the frozen initial model
    # definitions. Subsequent revisions must use explicit Alembic operations.
    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
