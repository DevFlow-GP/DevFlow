import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.deployment import Deployment


class DeploymentRepository:
    """Persistence operations for deployment rows."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_project(self, project_id: uuid.UUID) -> Deployment | None:
        return await self._session.scalar(
            select(Deployment).where(Deployment.project_id == project_id)
        )

    async def save(self, deployment: Deployment) -> Deployment:
        self._session.add(deployment)
        await self._session.commit()
        await self._session.refresh(deployment)
        return deployment

    async def delete(self, deployment: Deployment) -> None:
        await self._session.delete(deployment)
        await self._session.commit()
