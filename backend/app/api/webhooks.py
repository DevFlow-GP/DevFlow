import json
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request, status
from pydantic import BaseModel

from app.api.dependencies import get_jenkins_client, get_optional_github_client
from app.core.config import get_settings
from app.core.exceptions import (
    InvalidWebhookSignatureError,
    PushBuildsNotConfiguredError,
    WebhookTooLargeError,
)
from app.integrations.github import GitHubClient
from app.integrations.jenkins import JenkinsClient
from app.services.push_build_service import is_signed_by_github, parse_push, start_push_builds

router = APIRouter(prefix="/webhooks", tags=["webhooks"])

# GitHub never sends more than 25 MB.
MAX_BODY_BYTES = 25 * 1024 * 1024


class WebhookResult(BaseModel):
    status: str


async def signed_body(
    request: Request,
    x_hub_signature_256: Annotated[str | None, Header()] = None,
) -> bytes:
    """The raw body, once its signature proves GitHub sent it. This replaces the
    login token: GitHub has no DevFlow session."""
    secret = get_settings().github_webhook_secret
    if secret is None:
        raise PushBuildsNotConfiguredError()
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY_BYTES:
            raise WebhookTooLargeError()
    if not is_signed_by_github(bytes(body), x_hub_signature_256, secret):
        raise InvalidWebhookSignatureError()
    return bytes(body)


@router.post("/github", status_code=status.HTTP_202_ACCEPTED, response_model=WebhookResult)
async def github_webhook(
    # First, so an unsigned request learns nothing about the server's setup.
    body: Annotated[bytes, Depends(signed_body)],
    jenkins: Annotated[JenkinsClient, Depends(get_jenkins_client)],
    github: Annotated[GitHubClient | None, Depends(get_optional_github_client)],
    background_tasks: BackgroundTasks,
    x_github_event: Annotated[str | None, Header()] = None,
) -> WebhookResult:
    """Called by GitHub on every push; builds the projects tracking that branch.

    Answers right away and starts the builds afterwards: GitHub gives up after 10 seconds.
    """
    if x_github_event != "push":  # e.g. "ping", sent when the webhook is created
        return WebhookResult(status="ignored")
    try:
        push = parse_push(json.loads(body))
    except ValueError:
        push = None
    if push is None:
        return WebhookResult(status="ignored")
    background_tasks.add_task(start_push_builds, push, jenkins, github)
    return WebhookResult(status="accepted")
