"""deployments: each project's app on Cloud Run

Revision ID: 0009
Revises: 0008
Create Date: 2027-01-01

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

deployment_status = sa.Enum(
    "live", "failed", "deleting", "delete_failed", name="deployment_status"
)


def upgrade() -> None:
    op.create_table(
        "deployments",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("status", deployment_status, nullable=False),
        sa.Column("url", sa.String(2048), nullable=True),
        sa.Column("image", sa.String(512), nullable=True),
        sa.Column("build_number", sa.Integer(), nullable=False),
        sa.Column(
            "last_deploy_failed", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("deployed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_deployments_project_id_projects"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_deployments")),
        sa.UniqueConstraint("project_id", name=op.f("uq_deployments_project_id")),
    )


def downgrade() -> None:
    op.drop_table("deployments")
    deployment_status.drop(op.get_bind(), checkfirst=True)
