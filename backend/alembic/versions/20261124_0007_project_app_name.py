"""projects.name becomes the unique app name; start_command and port

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-24

The name now names the project's Jenkins job, image tag and hostname, so it
must be a DNS label and unique across all users. Existing names are converted
(e.g. "My Shop" -> "my-shop") and de-duplicated with a numeric suffix, oldest
project first. Their Jenkins jobs, named after the project id until now, are
renamed to the app name on their next build.
"""
import re
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MAX_LENGTH = 63


def _to_app_name(text: str) -> str:
    # A copy of app.schemas.project.to_app_name: migrations don't import app code.
    name = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return name[:MAX_LENGTH].rstrip("-") or "app"


def _unique(base: str, taken: set[str]) -> str:
    name, n = base, 2
    while name in taken:
        suffix = f"-{n}"
        name = f"{base[: MAX_LENGTH - len(suffix)].rstrip('-')}{suffix}"
        n += 1
    return name


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT id, name FROM projects ORDER BY created_at, id")).all()
    taken: set[str] = set()
    for project_id, name in rows:
        new_name = _unique(_to_app_name(name), taken)
        taken.add(new_name)
        if new_name != name:
            bind.execute(
                sa.text("UPDATE projects SET name = :name WHERE id = :id"),
                {"name": new_name, "id": project_id},
            )

    op.alter_column("projects", "name", type_=sa.String(MAX_LENGTH))
    op.create_unique_constraint(op.f("uq_projects_name"), "projects", ["name"])
    op.add_column("projects", sa.Column("start_command", sa.String(1000), nullable=True))
    op.add_column("projects", sa.Column("port", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("projects", "port")
    op.drop_column("projects", "start_command")
    op.drop_constraint(op.f("uq_projects_name"), "projects", type_="unique")
    op.alter_column("projects", "name", type_=sa.String(255))
