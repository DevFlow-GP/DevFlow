import re
import uuid
from datetime import datetime, timezone

from app.core.exceptions import (
    InvalidDeploymentUrlError,
    NotDeployedError,
    PermissionDeniedError,
    ProjectNotFoundError,
)
from app.models.deployment import Deployment, DeploymentStatus
from app.models.project import Project
from app.models.user import User
from app.repositories.deployment_repository import DeploymentRepository
from app.repositories.project_repository import ProjectRepository
from app.schemas.deployment import DeploymentReport
from app.services.pipeline_service import PipelineService


def is_app_url(url: str, project: Project) -> bool:
    """Whether `url` is the project's own Cloud Run address, e.g.
    https://app-my-shop-cunzwc2dla-ew.a.run.app. Checked because the website links
    to it, so a leaked token can't put any other address on a user's page."""
    return bool(re.fullmatch(rf"https://app-{re.escape(project.name)}-[a-z0-9.-]+\.run\.app", url))


class DeploymentService:
    """Keeps track of the apps running on Cloud Run, from what Jenkins reports."""

    def __init__(self, deployments: DeploymentRepository, projects: ProjectRepository) -> None:
        self._deployments = deployments
        self._projects = projects

    async def list_deployed_projects(self, user: User) -> list[Project]:
        """The user's and their team's projects that have a deployment."""
        return await self._projects.list_deployed(user.id)

    async def start_delete(
        self, user: User, project_id: uuid.UUID, pipelines: PipelineService
    ) -> int:
        """Start the build that takes the app offline; returns its Jenkins queue item id.

        The row is removed when that build reports back. Allowed while already
        deleting: the build may have died without reporting (e.g. its VM was stopped).
        """
        project = await self._projects.get_visible(project_id, user.id)
        if project is None:
            raise ProjectNotFoundError()
        if project.owner_id != user.id:
            raise PermissionDeniedError()
        deployment = project.deployment
        if deployment is None:
            raise NotDeployedError()
        queue_id = await pipelines.trigger_build(user, project_id, "delete")
        # Only once Jenkins accepted it, so a Jenkins outage changes nothing.
        deployment.status = DeploymentStatus.deleting
        await self._deployments.save(deployment)
        return queue_id

    async def record(self, report: DeploymentReport) -> None:
        project = await self._projects.get(report.project_id)
        if project is None:
            raise ProjectNotFoundError()
        deployment = await self._deployments.get_by_project(project.id)
        if report.action == "delete":
            await self._record_delete(deployment, report)
        else:
            await self._record_deploy(project, deployment, report)

    async def _record_deploy(
        self, project: Project, deployment: Deployment | None, report: DeploymentReport
    ) -> None:
        succeeded = report.result == "success"
        if succeeded and not is_app_url(report.url or "", project):
            raise InvalidDeploymentUrlError()
        if deployment is None:
            # Recorded even if it failed: Cloud Run may have created the service.
            deployment = Deployment(project_id=project.id, status=DeploymentStatus.failed)
        deployment.build_number = report.build_number
        if succeeded:
            deployment.status = DeploymentStatus.live
            deployment.url = report.url
            deployment.image = report.image
            deployment.last_deploy_failed = False
            deployment.deployed_at = datetime.now(timezone.utc)
        else:
            # Cloud Run keeps the previous version running, if there was one.
            deployment.last_deploy_failed = deployment.url is not None
        await self._deployments.save(deployment)

    async def _record_delete(self, deployment: Deployment | None, report: DeploymentReport) -> None:
        if deployment is None:  # an earlier report already said it's gone
            return
        if report.result == "success":
            await self._deployments.delete(deployment)
            return
        deployment.status = DeploymentStatus.delete_failed
        deployment.build_number = report.build_number
        await self._deployments.save(deployment)
