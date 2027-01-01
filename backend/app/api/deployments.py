import hmac
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.api.dependencies import CurrentUserDep, PipelineServiceDep, SessionDep
from app.core.config import get_settings
from app.core.exceptions import (
    DeploymentReportsNotConfiguredError,
    InvalidReportTokenError,
)
from app.repositories.deployment_repository import DeploymentRepository
from app.repositories.project_repository import ProjectRepository
from app.schemas.deployment import (
    DeploymentReport,
    DeploymentResponse,
    ProjectDeploymentResponse,
)
from app.schemas.pipeline import BuildQueued
from app.services.deployment_service import DeploymentService

router = APIRouter(tags=["deployments"])

_jenkins_scheme = HTTPBearer(auto_error=False, scheme_name="Jenkins")


def get_deployment_service(session: SessionDep) -> DeploymentService:
    return DeploymentService(DeploymentRepository(session), ProjectRepository(session))


DeploymentServiceDep = Annotated[DeploymentService, Depends(get_deployment_service)]


@router.get("/deployments", response_model=list[ProjectDeploymentResponse])
async def list_deployments(
    current_user: CurrentUserDep, deployments: DeploymentServiceDep
) -> list[ProjectDeploymentResponse]:
    """Deployed apps of your projects and your team's, most recently changed first."""
    return [
        ProjectDeploymentResponse(
            **DeploymentResponse.model_validate(project.deployment).model_dump(),
            project_id=project.id,
            project_name=project.name,
            owner_id=project.owner_id,
        )
        for project in await deployments.list_deployed_projects(current_user)
    ]


@router.delete(
    "/projects/{project_id}/deployment",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=BuildQueued,
)
async def delete_deployment(
    project_id: uuid.UUID,
    current_user: CurrentUserDep,
    deployments: DeploymentServiceDep,
    pipelines: PipelineServiceDep,
) -> BuildQueued:
    """Take the app offline and delete its images, in a Jenkins build. The project
    stays; its next build deploys it again."""
    return BuildQueued(
        queue_id=await deployments.start_delete(current_user, project_id, pipelines)
    )


async def require_jenkins_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_jenkins_scheme)],
) -> None:
    """Jenkins has no DevFlow session; it shares DEVFLOW_API_TOKEN with the backend."""
    expected = get_settings().devflow_api_token
    if expected is None:
        raise DeploymentReportsNotConfiguredError()
    sent = credentials.credentials if credentials else ""
    # As bytes: compare_digest raises on non-ASCII strings.
    if not hmac.compare_digest(sent.encode(), expected.encode()):
        raise InvalidReportTokenError()


@router.post(
    "/internal/deployments",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_jenkins_token)],
)
async def report_deployment(
    report: DeploymentReport, deployments: DeploymentServiceDep
) -> Response:
    """Called by Jenkins after it deployed or deleted an app, whether or not it worked."""
    await deployments.record(report)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
