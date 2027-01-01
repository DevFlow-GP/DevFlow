import uuid
from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.deployment import DeploymentStatus


class DeploymentReport(BaseModel):
    """What a build tells DevFlow after deploying or deleting an app. The contract
    with the JTE repo (libraries/devflow_api/steps/report_deployment.groovy)."""

    project_id: uuid.UUID
    action: Literal["deploy", "delete"]
    result: Literal["success", "failure"]
    build_number: int = Field(ge=1)
    # Only for a successful deploy.
    url: str | None = Field(default=None, max_length=2048)
    image: str | None = Field(default=None, max_length=512)

    @model_validator(mode="after")
    def deployed_app_has_an_address(self) -> Self:
        if self.action == "deploy" and self.result == "success" and not (self.url and self.image):
            raise ValueError("A successful deploy needs url and image")
        return self


class DeploymentResponse(BaseModel):
    """A project's app on Cloud Run."""

    model_config = ConfigDict(from_attributes=True)

    status: DeploymentStatus
    # The running version; None if no deploy has succeeded yet.
    url: str | None
    image: str | None
    # The build that reported last.
    build_number: int
    # A newer version failed to deploy; `url` still serves the older one.
    last_deploy_failed: bool
    deployed_at: datetime | None
    updated_at: datetime


class ProjectDeploymentResponse(DeploymentResponse):
    """A row of the Deployments page."""

    project_id: uuid.UUID
    project_name: str
    # Only the owner can delete the deployment.
    owner_id: uuid.UUID
