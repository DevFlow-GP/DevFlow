"""Builds started by a push to GitHub, not by a signed-in user.

GitHub calls POST /webhooks/github (app/api/webhooks.py) for every push to a repo
DevFlow added its webhook to. There's no login session behind such a call: it's
trusted because GitHub signs it with GITHUB_WEBHOOK_SECRET. The build then runs
as the project's owner, with their stored GitHub token.
"""

import hashlib
import hmac
import logging
import uuid
from dataclasses import dataclass
from typing import Any

from app.core.database import SessionLocal
from app.core.exceptions import AppError
from app.integrations.github import GitHubClient
from app.integrations.jenkins import JenkinsClient
from app.repositories.github_connection_repository import GitHubConnectionRepository
from app.repositories.project_repository import ProjectRepository
from app.repositories.user_repository import UserRepository
from app.services.github_service import GitHubService
from app.services.pipeline_service import PipelineService

logger = logging.getLogger(__name__)

_BRANCH_REF = "refs/heads/"


@dataclass(frozen=True)
class Push:
    github_repo_id: int
    branch: str


def is_signed_by_github(body: bytes, signature: str | None, secret: str) -> bool:
    """`signature` is the X-Hub-Signature-256 header: "sha256=<hex HMAC of the raw body>"."""
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    # As bytes: compare_digest raises on non-ASCII strings.
    return hmac.compare_digest(expected.encode(), (signature or "").encode())


def parse_push(payload: Any) -> Push | None:
    """None for anything that isn't new code on a branch: a tag, or a deleted branch."""
    if not isinstance(payload, dict) or payload.get("deleted"):
        return None
    ref, repository = payload.get("ref"), payload.get("repository")
    repo_id = repository.get("id") if isinstance(repository, dict) else None
    if not isinstance(ref, str) or not ref.startswith(_BRANCH_REF) or not isinstance(repo_id, int):
        return None
    return Push(github_repo_id=repo_id, branch=ref.removeprefix(_BRANCH_REF))


async def start_push_builds(
    push: Push,
    jenkins: JenkinsClient,
    github: GitHubClient | None,
) -> None:
    """Build every project that tracks the pushed branch.

    Runs after GitHub got its answer (it waits only 10 seconds), so it opens its
    own database sessions and can only report problems in the log. One project
    failing doesn't stop the others.
    """
    async with SessionLocal() as session:
        targets = await ProjectRepository(session).list_push_targets(
            push.github_repo_id, push.branch
        )
    for project_id, owner_id in targets:
        try:
            await _build(project_id, owner_id, jenkins, github)
        except AppError as exc:
            logger.warning("Push build of project %s not started: %s", project_id, exc.detail)
        except Exception:
            logger.exception("Push build of project %s failed to start", project_id)


async def _build(
    project_id: uuid.UUID,
    owner_id: uuid.UUID,
    jenkins: JenkinsClient,
    github: GitHubClient | None,
) -> None:
    async with SessionLocal() as session:
        users = UserRepository(session)
        owner = await users.get_by_id(owner_id)
        if owner is None or not owner.is_active:
            return
        github_service = (
            GitHubService(GitHubConnectionRepository(session), users, github) if github else None
        )
        pipelines = PipelineService(ProjectRepository(session), jenkins, github_service)
        queue_id = await pipelines.trigger_build(owner, project_id)
        logger.info("Push started a build of project %s (queue item %s)", project_id, queue_id)
