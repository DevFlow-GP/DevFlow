import uuid
from datetime import datetime
from enum import Enum

from sqlalchemy import ForeignKey, String, func, text
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPrimaryKeyMixin


class DeploymentStatus(str, Enum):
    live = "live"
    # No version has ever started. Cloud Run may still hold the service, so it
    # can be deleted like any other.
    failed = "failed"
    deleting = "deleting"
    delete_failed = "delete_failed"


class Deployment(UUIDPrimaryKeyMixin, Base):
    """A project's app on Cloud Run, as Jenkins last reported it.

    One row per project, because each app is one Cloud Run service. It's removed
    once the app is deleted; earlier deploys are in the build history.
    """

    __tablename__ = "deployments"

    # RESTRICT: a project can't disappear while its app is still online.
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="RESTRICT"),
        unique=True,
    )
    status: Mapped[DeploymentStatus] = mapped_column(
        SAEnum(DeploymentStatus, name="deployment_status")
    )
    # The running version: its public address and image. None until a deploy succeeds.
    url: Mapped[str | None] = mapped_column(String(2048))
    image: Mapped[str | None] = mapped_column(String(512))
    # The Jenkins build that reported last.
    build_number: Mapped[int]
    # A newer version failed to deploy; the one above is still running.
    last_deploy_failed: Mapped[bool] = mapped_column(server_default=text("false"), default=False)
    # The last successful deploy.
    deployed_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(),
        onupdate=func.now(),
    )
