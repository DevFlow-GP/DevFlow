"""projects.webhook_id: the GitHub webhook that builds the project on push

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-30

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Existing projects have no webhook: push builds are off until turned on.
    op.add_column("projects", sa.Column("webhook_id", sa.BigInteger(), nullable=True))


def downgrade() -> None:
    op.drop_column("projects", "webhook_id")
