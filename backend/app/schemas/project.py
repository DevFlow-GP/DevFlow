import re
import uuid
from datetime import datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.project import Pipeline
from app.schemas.deployment import DeploymentResponse
from app.schemas.github import validate_branch_name

# "owner/repo" using GitHub's allowed characters. Validated strictly because it
# is interpolated into the GitHub API URL.
REPO_FULL_NAME_PATTERN = r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9._-]{1,100}$"
# The app name: a DNS label, because it becomes part of the app's address. Also a valid
# Jenkins job name and image name, and safe in Jenkins API URLs. Cloud Run allows 49
# characters, and the pipeline adds "app-" in front.
APP_NAME_PATTERN = r"^[a-z0-9](?:[a-z0-9-]{0,43}[a-z0-9])?$"
APP_NAME_MAX_LENGTH = 45
APP_NAME_ERROR = (
    "Use lowercase letters, digits and '-' (not at the start or end), "
    f"at most {APP_NAME_MAX_LENGTH} characters"
)
START_COMMAND_MAX_LENGTH = 1000


def to_app_name(text: str) -> str:
    """A valid app name derived from `text`, e.g. a repo name: "My_Shop.v2" -> "my-shop-v2"."""
    name = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return name[:APP_NAME_MAX_LENGTH].rstrip("-") or "app"


def validate_app_name(value: str) -> str:
    if not re.fullmatch(APP_NAME_PATTERN, value):
        raise ValueError(APP_NAME_ERROR)
    return value


def clean_start_command(value: str | None) -> str | None:
    """Blank means "let the pipeline detect it"."""
    if value is None:
        return None
    value = value.strip()
    if "\n" in value or "\r" in value:
        raise ValueError("The start command must be a single line")
    return value or None


class ProjectCreate(BaseModel):
    repo_full_name: str = Field(
        pattern=REPO_FULL_NAME_PATTERN,
        examples=["octocat/hello-world"],
    )
    # The app name. Defaults to the repository's name, made into a valid app name.
    name: str | None = Field(default=None, examples=["hello-world"])
    # Defaults to the repository's description when omitted.
    description: str | None = Field(default=None, max_length=2000)
    # The branch to build and deploy. Defaults to the repository's default branch.
    branch: str | None = Field(default=None, examples=["main"])
    # The JTE template that builds it. Picked from the repository's language when omitted.
    pipeline: Pipeline | None = None
    # How the container starts the app; omitted means the pipeline detects it.
    start_command: str | None = Field(
        default=None,
        max_length=START_COMMAND_MAX_LENGTH,
        examples=["uvicorn main:app --host 0.0.0.0 --port $PORT"],
    )
    port: int | None = Field(default=None, ge=1, le=65535)

    @field_validator("repo_full_name")
    @classmethod
    def reject_dot_segments(cls, value: str) -> str:
        if value.split("/", 1)[1] in {".", ".."}:
            raise ValueError("Invalid repository name")
        return value

    @field_validator("name")
    @classmethod
    def check_name(cls, value: str | None) -> str | None:
        return None if value is None else validate_app_name(value)

    @field_validator("branch")
    @classmethod
    def check_branch(cls, value: str | None) -> str | None:
        return None if value is None else validate_branch_name(value)

    @field_validator("start_command")
    @classmethod
    def check_start_command(cls, value: str | None) -> str | None:
        return clean_start_command(value)


class ProjectUpdate(BaseModel):
    """Only the fields sent are changed. `description`, `start_command` and
    `port` can be cleared with null.

    A new `name` also renames the project's Jenkins job."""

    name: str | None = None
    description: str | None = Field(default=None, max_length=2000)
    branch: str | None = None
    pipeline: Pipeline | None = None
    start_command: str | None = Field(default=None, max_length=START_COMMAND_MAX_LENGTH)
    port: int | None = Field(default=None, ge=1, le=65535)

    @field_validator("name")
    @classmethod
    def check_name(cls, value: str | None) -> str | None:
        return None if value is None else validate_app_name(value)

    @field_validator("branch")
    @classmethod
    def check_branch(cls, value: str | None) -> str | None:
        return None if value is None else validate_branch_name(value)

    @field_validator("start_command")
    @classmethod
    def check_start_command(cls, value: str | None) -> str | None:
        return clean_start_command(value)

    @model_validator(mode="after")
    def required_fields_cannot_be_cleared(self) -> Self:
        for field in ("name", "branch", "pipeline"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    # The app name: unique across DevFlow; also the Jenkins job's name.
    name: str
    description: str | None
    repo_url: str | None
    repo_full_name: str
    default_branch: str
    branch: str
    is_private: bool
    pipeline: Pipeline
    # Full name of the project's Jenkins job, set by DevFlow on the first build; read-only.
    jenkins_job: str | None
    start_command: str | None
    port: int | None
    # Whether a push to `branch` starts a build.
    push_builds: bool
    # The running app; None when it isn't deployed.
    deployment: DeploymentResponse | None
    owner_id: uuid.UUID
    team_id: uuid.UUID | None
    created_at: datetime
