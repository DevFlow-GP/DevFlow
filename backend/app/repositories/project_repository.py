import uuid

from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.deployment import Deployment
from app.models.project import Project
from app.models.team import user_teams


def _visible_to(user_id: uuid.UUID) -> ColumnElement[bool]:
    """A user sees projects they own, plus projects of any team they're in."""
    user_team_ids = select(user_teams.c.team_id).where(user_teams.c.user_id == user_id)
    return or_(Project.owner_id == user_id, Project.team_id.in_(user_team_ids))


class ProjectRepository:
    """Persistence operations for project rows."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_visible(self, user_id: uuid.UUID) -> list[Project]:
        result = await self._session.scalars(
            select(Project)
            .where(_visible_to(user_id))
            .order_by(Project.created_at.desc())
        )
        return list(result)

    async def list_deployed(self, user_id: uuid.UUID) -> list[Project]:
        """Visible projects that have a deployment, most recently changed first."""
        result = await self._session.scalars(
            select(Project)
            .join(Project.deployment)
            .where(_visible_to(user_id))
            .order_by(Deployment.updated_at.desc())
        )
        return list(result)

    async def get(self, project_id: uuid.UUID) -> Project | None:
        """Any user's project: only for callers that aren't a signed-in user."""
        return await self._session.get(Project, project_id)

    async def get_visible(
        self,
        project_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> Project | None:
        return await self._session.scalar(
            select(Project).where(Project.id == project_id, _visible_to(user_id))
        )

    async def get_by_owner_and_repo(
        self,
        owner_id: uuid.UUID,
        github_repo_id: int,
    ) -> Project | None:
        return await self._session.scalar(
            select(Project).where(
                Project.owner_id == owner_id,
                Project.github_repo_id == github_repo_id,
            )
        )

    async def get_by_name(self, name: str) -> Project | None:
        """Any user's project: app names are unique across DevFlow."""
        return await self._session.scalar(select(Project).where(Project.name == name))

    async def list_push_targets(
        self, github_repo_id: int, branch: str
    ) -> list[tuple[uuid.UUID, uuid.UUID]]:
        """(project id, owner id) of the projects to build after a push to `branch`."""
        rows = await self._session.execute(
            select(Project.id, Project.owner_id).where(
                Project.github_repo_id == github_repo_id,
                Project.branch == branch,
                Project.webhook_id.is_not(None),
            )
        )
        return [(project_id, owner_id) for project_id, owner_id in rows]

    async def list_owned(self, owner_id: uuid.UUID) -> list[Project]:
        result = await self._session.scalars(select(Project).where(Project.owner_id == owner_id))
        return list(result)

    async def is_webhook_shared(self, project: Project) -> bool:
        """Whether another project of the same repo still needs the webhook."""
        other = await self._session.scalar(
            select(Project.id)
            .where(
                Project.github_repo_id == project.github_repo_id,
                Project.webhook_id.is_not(None),
                Project.id != project.id,
            )
            .limit(1)
        )
        return other is not None

    async def first_team_id(self, user_id: uuid.UUID) -> uuid.UUID | None:
        # Prototype: a company user is in exactly one team (the company's Default team).
        return await self._session.scalar(
            select(user_teams.c.team_id).where(user_teams.c.user_id == user_id).limit(1)
        )

    async def save(self, project: Project) -> Project:
        self._session.add(project)
        try:
            await self._session.commit()
        except IntegrityError:
            await self._session.rollback()
            raise
        await self._session.refresh(project)
        return project

    async def delete(self, project: Project) -> None:
        await self._session.delete(project)
        await self._session.commit()
