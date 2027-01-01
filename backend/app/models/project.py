import uuid
from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.deployment import Deployment
    from app.models.team import Team
    from app.models.user import User


class Pipeline(str, Enum):
    """Which JTE template builds the project: the folder user-apps/<value> in Jenkins."""

    python = "python"
    node = "node"
    go = "go"
    dockerfile = "dockerfile"


class Project(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "projects"
    __table_args__ = (UniqueConstraint("owner_id", "github_repo_id"),)

    # The app name: unique across DevFlow, because it names the project's
    # Jenkins job, its image and its Cloud Run service. Lowercase letters, digits
    # and '-'; new names have at most 45 characters (see app/schemas/project.py).
    name: Mapped[str] = mapped_column(String(63), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    repo_url: Mapped[str | None] = mapped_column(String(2048))
    # GitHub's numeric id survives repo renames/transfers; full_name is for display/API calls.
    github_repo_id: Mapped[int] = mapped_column(BigInteger)
    repo_full_name: Mapped[str] = mapped_column(String(255))
    # The repo's default branch on GitHub, as of project creation.
    default_branch: Mapped[str] = mapped_column(String(255))
    # The branch the user chose to build and deploy; pipelines will build pushes to it.
    branch: Mapped[str] = mapped_column(String(255))
    is_private: Mapped[bool]
    pipeline: Mapped[Pipeline] = mapped_column(SAEnum(Pipeline, name="project_pipeline"))
    # Full name of the Jenkins job DevFlow created for this project (see
    # app/services/jenkins_jobs.py). None until the first build.
    jenkins_job: Mapped[str | None] = mapped_column(String(255))
    # How the built container starts the app; None lets the pipeline detect it
    # (the repo's Procfile web: line, main.py or app.py).
    start_command: Mapped[str | None] = mapped_column(String(1000))
    # Port the app listens on; None means the pipeline's default (8000).
    port: Mapped[int | None] = mapped_column(Integer)
    # GitHub's id of the webhook that reports pushes to DevFlow; None: push builds
    # are off. Projects of the same repo share one webhook.
    webhook_id: Mapped[int | None] = mapped_column(BigInteger)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
    )
    team_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("teams.id", ondelete="SET NULL"),
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    owner: Mapped["User"] = relationship(back_populates="owned_projects")
    team: Mapped["Team | None"] = relationship(back_populates="projects")
    # Loaded with the project, because async sessions can't load it later.
    # passive_deletes: leave the row alone, so the database refuses to delete a deployed project.
    deployment: Mapped["Deployment | None"] = relationship(
        lazy="selectin", passive_deletes="all"
    )

    @property
    def push_builds(self) -> bool:
        """Whether a push to `branch` starts a build."""
        return self.webhook_id is not None
