import logging
import uuid

from sqlalchemy.exc import IntegrityError

from app.core.exceptions import (
    AccountHasDeploymentsError,
    AppError,
    JenkinsJobExistsError,
    JenkinsUnavailableError,
    PermissionDeniedError,
    ProjectDeployedError,
    ProjectAlreadyExistsError,
    ProjectNameTakenError,
    ProjectNotFoundError,
    PushBuildsNotConfiguredError,
)
from app.integrations.jenkins import JenkinsClient, JenkinsError
from app.models.project import Project
from app.models.user import User
from app.repositories.project_repository import ProjectRepository
from app.schemas.project import ProjectCreate, ProjectUpdate, to_app_name
from app.services.github_service import GitHubService
from app.services.jenkins_jobs import is_project_job, job_name, pipeline_for_language

logger = logging.getLogger(__name__)


def _is_name_conflict(exc: IntegrityError) -> bool:
    return "uq_projects_name" in str(exc.orig)


class ProjectService:
    """Projects: a GitHub repository registered on DevFlow for deployment."""

    def __init__(
        self,
        projects: ProjectRepository,
        jenkins: JenkinsClient | None = None,
    ) -> None:
        self._projects = projects
        # None when Jenkins isn't configured; projects work without it.
        self._jenkins = jenkins

    async def create(
        self,
        owner: User,
        payload: ProjectCreate,
        github: GitHubService,
    ) -> Project:
        # Confirms the repo exists and the owner's GitHub access level allows it.
        repo = await github.get_repository(owner, payload.repo_full_name)
        if await self._projects.get_by_owner_and_repo(owner.id, repo.id) is not None:
            raise ProjectAlreadyExistsError()
        name = payload.name or to_app_name(repo.name)
        if await self._projects.get_by_name(name) is not None:
            raise ProjectNameTakenError(name)
        branch = payload.branch or repo.default_branch
        await github.ensure_branch_exists(owner, repo, branch)

        description = (
            payload.description
            if "description" in payload.model_fields_set
            else repo.description
        )
        project = Project(
            id=uuid.uuid4(),
            name=name,
            description=description,
            repo_url=repo.html_url,
            github_repo_id=repo.id,
            repo_full_name=repo.full_name,
            default_branch=repo.default_branch,
            branch=branch,
            is_private=repo.private,
            pipeline=payload.pipeline or pipeline_for_language(repo.language),
            start_command=payload.start_command,
            port=payload.port,
            owner_id=owner.id,
            team_id=await self._projects.first_team_id(owner.id),
        )
        # The job is created on the first build; a job someone made by hand
        # under that name would be in the way.
        await self._check_job_name_free(job_name(project), project, required=False)
        try:
            project = await self._projects.save(project)
        except IntegrityError as exc:
            if _is_name_conflict(exc):
                raise ProjectNameTakenError(name) from exc
            raise ProjectAlreadyExistsError() from exc

        # Build on push by default. The project is fine without it: its settings
        # show that it's off and let the owner try again.
        try:
            project = await self._add_webhook(owner, project, github)
        except PushBuildsNotConfiguredError:
            pass
        except AppError as exc:
            logger.warning("No push builds for new project %s: %s", project.id, exc.detail)
        return project

    async def list_for(self, user: User) -> list[Project]:
        return await self._projects.list_visible(user.id)

    async def get(self, user: User, project_id: uuid.UUID) -> Project:
        project = await self._projects.get_visible(project_id, user.id)
        if project is None:
            raise ProjectNotFoundError()
        return project

    async def update(
        self,
        user: User,
        project_id: uuid.UUID,
        payload: ProjectUpdate,
        github: GitHubService,
    ) -> Project:
        project = await self._get_owned(user, project_id)
        # ProjectUpdate rejects `branch: null`, so None here means "not sent".
        if payload.branch is not None and payload.branch != project.branch:
            # Re-fetch the repo: access may have changed since the project was created.
            repo = await github.get_repository(user, project.repo_full_name)
            await github.ensure_branch_exists(user, repo, payload.branch)

        new_name = payload.name if payload.name not in (None, project.name) else None
        new_pipeline = (
            payload.pipeline if payload.pipeline not in (None, project.pipeline) else None
        )
        if new_name is not None:
            # The Cloud Run service and images are named after the app.
            if project.deployment is not None:
                raise ProjectDeployedError("rename")
            taken_by = await self._projects.get_by_name(new_name)
            if taken_by is not None and taken_by.id != project.id:
                raise ProjectNameTakenError(new_name)
            # Reject the rename unless Jenkins confirms no other job has the name.
            target = job_name(project, name=new_name, pipeline=new_pipeline)
            await self._check_job_name_free(target, project, required=True)

        renamed_job: tuple[str, str] | None = None  # (new job, old short name), to undo
        if new_pipeline is not None:
            # The job lives in its template's folder, so a new pipeline means a
            # new job; the next build creates it.
            await self._delete_job(project)
            project.jenkins_job = None
        elif new_name is not None and project.jenkins_job is not None:
            renamed_job = await self._rename_job(project, new_name)

        for field in payload.model_fields_set:
            setattr(project, field, getattr(payload, field))
        try:
            return await self._projects.save(project)
        except IntegrityError as exc:
            if renamed_job is not None:
                await self._undo_rename(*renamed_job)
            if _is_name_conflict(exc):
                raise ProjectNameTakenError(project.name) from exc
            raise

    async def delete(
        self,
        user: User,
        project_id: uuid.UUID,
        github: GitHubService | None,
    ) -> None:
        project = await self._get_owned(user, project_id)
        # Its Jenkins job is what takes the app offline, so that has to happen first.
        if project.deployment is not None:
            raise ProjectDeployedError("delete")
        await self._remove_webhook(user, project, github)
        await self._delete_job(project)
        await self._projects.delete(project)

    async def prepare_account_deletion(self, user: User, github: GitHubService | None) -> None:
        """Remove what the user's projects have on GitHub and Jenkins, while the
        user's GitHub token still works. Refuses if any of their apps is deployed.

        A Jenkins job left behind would block its app name for everyone.
        """
        projects = await self._projects.list_owned(user.id)
        deployed = [project.name for project in projects if project.deployment is not None]
        if deployed:
            raise AccountHasDeploymentsError(deployed)
        for project in projects:
            await self._remove_webhook(user, project, github)
            await self._delete_job(project)

    # --- builds on push -----------------------------------------------------------

    async def enable_push_builds(
        self, user: User, project_id: uuid.UUID, github: GitHubService
    ) -> Project:
        """Also repairs the webhook if it's already on, e.g. after DevFlow's public URL changed."""
        return await self._add_webhook(user, await self._get_owned(user, project_id), github)

    async def disable_push_builds(
        self, user: User, project_id: uuid.UUID, github: GitHubService | None
    ) -> Project:
        project = await self._get_owned(user, project_id)
        await self._remove_webhook(user, project, github)
        project.webhook_id = None
        return await self._projects.save(project)


    async def _add_webhook(self, owner: User, project: Project, github: GitHubService) -> Project:
        project.webhook_id = await github.put_push_webhook(
            owner, project.repo_full_name, project.webhook_id
        )
        return await self._projects.save(project)

    async def _remove_webhook(
        self, owner: User, project: Project, github: GitHubService | None
    ) -> None:
        """Best effort: a webhook left on GitHub is harmless, because pushes only
        build projects that have push builds on."""
        if github is None or project.webhook_id is None:
            return
        if await self._projects.is_webhook_shared(project):
            return
        try:
            await github.delete_webhook(owner, project.repo_full_name, project.webhook_id)
        except AppError as exc:
            logger.warning("Could not delete the webhook of project %s: %s", project.id, exc.detail)

    async def _check_job_name_free(self, job: str, project: Project, *, required: bool) -> None:
        """Raise JenkinsJobExistsError if `job` exists and isn't this project's.

        required: if Jenkins can't be asked, refuse (JenkinsUnavailableError)
        instead of going ahead. Creating a project doesn't need Jenkins; the
        first build checks again before using the job.
        """
        if self._jenkins is None:
            return
        try:
            description = await self._jenkins.get_job_description(job)
        except JenkinsError as exc:
            if required:
                raise JenkinsUnavailableError() from exc
            logger.warning("Could not check Jenkins for job %s: %s", job, exc)
            return
        if description is not None and not is_project_job(job, description, project):
            raise JenkinsJobExistsError(job)

    async def _rename_job(self, project: Project, new_name: str) -> tuple[str, str] | None:
        """Rename the project's job on Jenkins; returns (new job, old name) for undoing.

        A job that's gone from Jenkins (or was never this project's) is just
        forgotten: the next build creates one under the new name.
        """
        assert self._jenkins is not None and project.jenkins_job is not None
        old_job = project.jenkins_job
        folder, _, old_name = old_job.rpartition("/")
        try:
            description = await self._jenkins.get_job_description(old_job)
            if description is None or not is_project_job(old_job, description, project):
                project.jenkins_job = None
                return None
            await self._jenkins.rename_job(old_job, new_name)
        except JenkinsError as exc:
            raise JenkinsUnavailableError() from exc
        project.jenkins_job = f"{folder}/{new_name}"
        return project.jenkins_job, old_name

    async def _undo_rename(self, job: str, old_name: str) -> None:
        assert self._jenkins is not None
        try:
            await self._jenkins.rename_job(job, old_name)
        except JenkinsError as exc:
            logger.error("Could not rename Jenkins job %s back to %s: %s", job, old_name, exc)

    async def _delete_job(self, project: Project) -> None:
        """Best effort: a Jenkins outage must not block changing or deleting a project.

        Only touches the project's own job, never one made by hand.
        """
        job = project.jenkins_job
        if self._jenkins is None or job is None:
            return
        try:
            description = await self._jenkins.get_job_description(job)
            if description is not None and is_project_job(job, description, project):
                await self._jenkins.delete_job(job)
        except JenkinsError as exc:
            logger.warning(
                "Could not delete Jenkins job %s of project %s: %s", job, project.id, exc
            )

    async def _get_owned(self, user: User, project_id: uuid.UUID) -> Project:
        # Teammates can view a project; only its owner can change or delete it.
        project = await self.get(user, project_id)
        if project.owner_id != user.id:
            raise PermissionDeniedError()
        return project
