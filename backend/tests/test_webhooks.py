import hashlib
import hmac
import json

import httpx
import pytest
from httpx import AsyncClient, Response

from app.core.config import get_settings
from app.integrations import github as github_module
from app.integrations.github import GitHubClient
from tests.conftest import REGISTER_PAYLOAD, auth_header, connect_github, register_user
from tests.fakes import FakeGitHubClient, FakeJenkinsClient, make_repo

PUBLIC, PRIVATE = "octocat/hello-world", "octocat/secret-app"
SECRET = "test-only-webhook-secret-32-bytes-long"


@pytest.fixture
def jenkins(fake_github: FakeGitHubClient, fake_jenkins: FakeJenkinsClient) -> FakeJenkinsClient:
    fake_github.repos = [make_repo(101, PUBLIC), make_repo(202, PRIVATE, private=True)]
    return fake_jenkins


async def _project(
    client: AsyncClient,
    fake: FakeGitHubClient,
    *,
    email: str = "dev@example.com",
    **payload: str,
) -> tuple[str, dict]:
    token = await register_user(client, email)
    await connect_github(client, fake, token, github_token=f"gho_{email}", code=email)
    created = await client.post(
        "/projects", json={"repo_full_name": PUBLIC, **payload}, headers=auth_header(token)
    )
    assert created.status_code == 201, created.text
    return token, created.json()


async def _push(
    client: AsyncClient,
    *,
    repo_id: int = 101,
    ref: str = "refs/heads/main",
    event: str = "push",
    secret: str = SECRET,
    **extra: object,
) -> Response:
    """What GitHub sends: signed, and without any DevFlow login."""
    body = json.dumps({"ref": ref, "repository": {"id": repo_id}, **extra}).encode()
    signature = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return await client.post(
        "/webhooks/github",
        content=body,
        headers={"X-GitHub-Event": event, "X-Hub-Signature-256": signature},
    )


# --- pushes -------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_push_to_the_tracked_branch_starts_a_build_without_a_session(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    _, project = await _project(client, fake_github)
    assert project["push_builds"] is True

    response = await _push(client)

    assert response.status_code == 202
    assert response.json() == {"status": "accepted"}
    (params,) = jenkins.params.values()
    assert params["DEVFLOW_PROJECT_ID"] == project["id"]
    assert params["GIT_BRANCH"] == "main"


@pytest.mark.asyncio
async def test_push_build_of_a_private_repo_uses_the_owners_stored_token(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    await _project(client, fake_github, repo_full_name=PRIVATE)
    await _push(client, repo_id=202)
    assert len(jenkins.params) == 1
    assert list(jenkins.credentials.values()) == [("octocat", "gho_dev@example.com")]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "push",
    [
        {"ref": "refs/heads/other"},
        {"ref": "refs/tags/main"},
        {"repo_id": 999},
        {"deleted": True},
        {"event": "ping"},
    ],
)
async def test_other_events_do_not_build(
    client: AsyncClient,
    jenkins: FakeJenkinsClient,
    fake_github: FakeGitHubClient,
    push: dict,
) -> None:
    await _project(client, fake_github)
    assert (await _push(client, **push)).status_code == 202
    assert jenkins.params == {}


@pytest.mark.asyncio
async def test_wrong_or_missing_signature_is_rejected(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    await _project(client, fake_github)
    assert (await _push(client, secret="wrong")).status_code == 401
    unsigned = await client.post(
        "/webhooks/github", content=b"{}", headers={"X-GitHub-Event": "push"}
    )
    assert unsigned.status_code == 401
    assert jenkins.params == {}


@pytest.mark.asyncio
async def test_signed_garbage_is_ignored(client: AsyncClient, jenkins: FakeJenkinsClient) -> None:
    for body in (b"not json", b"[]", b'{"ref": 1, "repository": null}'):
        signature = "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
        response = await client.post(
            "/webhooks/github",
            content=body,
            headers={"X-GitHub-Event": "push", "X-Hub-Signature-256": signature},
        )
        assert response.json() == {"status": "ignored"}


@pytest.mark.asyncio
async def test_webhook_returns_503_when_not_configured(
    client: AsyncClient, jenkins: FakeJenkinsClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "github_webhook_secret", None)
    assert (await _push(client)).status_code == 503


@pytest.mark.asyncio
async def test_one_project_failing_does_not_stop_the_others(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    first, _ = await _project(
        client, fake_github, email="a@example.com", repo_full_name=PRIVATE, name="app-a"
    )
    _, second = await _project(
        client, fake_github, email="b@example.com", repo_full_name=PRIVATE, name="app-b"
    )
    # The first owner's token can no longer clone the private repo.
    fake_github.invalid_tokens.add("gho_a@example.com")

    assert (await _push(client, repo_id=202)).status_code == 202
    assert [p["DEVFLOW_PROJECT_ID"] for p in jenkins.params.values()] == [second["id"]]
    status = await client.get("/github/connection", headers=auth_header(first))
    assert status.json()["connected"] is False


# --- turning it on and off --------------------------------------------------------------


@pytest.mark.asyncio
async def test_project_is_created_even_if_the_webhook_is_refused(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    fake_github.webhooks_allowed = False
    token, project = await _project(client, fake_github)
    assert project["push_builds"] is False
    await _push(client)
    assert jenkins.params == {}

    url = f"/projects/{project['id']}/push-builds"
    assert (await client.put(url, headers=auth_header(token))).status_code == 403
    fake_github.webhooks_allowed = True
    enabled = await client.put(url, headers=auth_header(token))
    assert enabled.json()["push_builds"] is True
    await _push(client)
    assert len(jenkins.params) == 1


@pytest.mark.asyncio
async def test_turning_it_off_removes_the_webhook(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    token, project = await _project(client, fake_github)
    response = await client.delete(
        f"/projects/{project['id']}/push-builds", headers=auth_header(token)
    )
    assert response.json()["push_builds"] is False
    assert fake_github.webhooks[PUBLIC] == {}
    await _push(client)
    assert jenkins.params == {}


@pytest.mark.asyncio
async def test_only_the_owner_can_change_it(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    _, project = await _project(client, fake_github)
    stranger = await register_user(client, "other@example.com")
    url = f"/projects/{project['id']}/push-builds"
    assert (await client.put(url, headers=auth_header(stranger))).status_code == 404
    assert (await client.delete(url, headers=auth_header(stranger))).status_code == 404


@pytest.mark.asyncio
async def test_projects_of_one_repo_share_a_webhook_until_the_last_is_deleted(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    first, one = await _project(client, fake_github, email="a@example.com", name="app-a")
    second, two = await _project(client, fake_github, email="b@example.com", name="app-b")
    assert len(fake_github.webhooks[PUBLIC]) == 1
    await _push(client)
    assert len(jenkins.params) == 2

    await client.delete(f"/projects/{one['id']}", headers=auth_header(first))
    assert len(fake_github.webhooks[PUBLIC]) == 1
    await client.delete(f"/projects/{two['id']}", headers=auth_header(second))
    assert fake_github.webhooks[PUBLIC] == {}


@pytest.mark.asyncio
async def test_deleting_the_account_removes_its_webhooks(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    token, _ = await _project(client, fake_github)
    response = await client.request(
        "DELETE",
        "/users/me",
        json={"password": REGISTER_PAYLOAD["password"]},
        headers=auth_header(token),
    )
    assert response.status_code == 204
    assert fake_github.webhooks[PUBLIC] == {}


# --- the real client's requests to GitHub -------------------------------------------------


@pytest.mark.asyncio
async def test_client_reuses_updates_and_recreates_webhooks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hooks: dict[int, dict] = {}
    calls: list[str] = []

    def github(request: httpx.Request) -> httpx.Response:
        calls.append(request.method)
        body = json.loads(request.content) if request.content else {}
        last = request.url.path.rsplit("/", 1)[1]
        if request.method == "GET":
            return httpx.Response(200, json=[{"id": i, **h} for i, h in hooks.items()])
        if request.method == "POST":
            hooks[len(calls)] = body
            return httpx.Response(201, json={"id": len(calls)})
        if int(last) not in hooks:
            return httpx.Response(404)
        if request.method == "DELETE":
            del hooks[int(last)]
            return httpx.Response(204)
        hooks[int(last)] = body
        return httpx.Response(200, json={"id": int(last)})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        github_module.httpx,
        "AsyncClient",
        lambda **kwargs: real_client(transport=httpx.MockTransport(github), **kwargs),
    )
    gh = GitHubClient(client_id="id", client_secret="s", redirect_uri="http://x")
    url = "https://one.test/webhooks/github"

    created = await gh.put_push_webhook("t", PUBLIC, url=url, secret=SECRET)
    assert hooks[created]["events"] == ["push"]
    assert hooks[created]["config"]["secret"] == SECRET
    # Another project of the same repo finds it by URL.
    assert await gh.put_push_webhook("t", PUBLIC, url=url, secret=SECRET) == created
    # A new tunnel address updates it in place.
    moved = "https://two.test/webhooks/github"
    assert (
        await gh.put_push_webhook("t", PUBLIC, url=moved, secret=SECRET, webhook_id=created)
        == created
    )
    assert [hook["config"]["url"] for hook in hooks.values()] == [moved]
    # Deleted on GitHub: added again.
    await gh.delete_webhook("t", PUBLIC, created)
    again = await gh.put_push_webhook("t", PUBLIC, url=moved, secret=SECRET, webhook_id=created)
    assert again in hooks
    await gh.delete_webhook("t", PUBLIC, 12345)  # already gone: fine
