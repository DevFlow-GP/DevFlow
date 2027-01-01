import uuid

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.deployment import Deployment, DeploymentStatus
from app.models.team import user_teams
from tests.conftest import auth_header, connect_github, register_user, user_id
from tests.fakes import FakeGitHubClient, FakeJenkinsClient, make_repo

URL = "https://app-hello-world-cunzwc2dla-ew.a.run.app"
IMAGE = "europe-west1-docker.pkg.dev/devflow-gp/user-apps/hello-world:98ce0fd"
JENKINS_TOKEN = "test-only-deployment-report-token"


@pytest.fixture
def jenkins(fake_github: FakeGitHubClient, fake_jenkins: FakeJenkinsClient) -> FakeJenkinsClient:
    fake_github.repos = [make_repo(101, "octocat/hello-world")]
    return fake_jenkins


async def _project(
    client: AsyncClient,
    fake_github: FakeGitHubClient,
    *,
    email: str = "dev@example.com",
    repo: str = "octocat/hello-world",
    name: str | None = None,
    **register_overrides: str,
) -> tuple[str, dict]:
    """A user with a (never built) project; returns (token, project)."""
    token = await register_user(client, email, **register_overrides)
    await connect_github(client, fake_github, token, github_token=f"gho_{email}", code=email)
    created = await client.post(
        "/projects", json={"repo_full_name": repo, "name": name}, headers=auth_header(token)
    )
    assert created.status_code == 201, created.text
    return token, created.json()


async def _report(
    client: AsyncClient,
    project_id: str,
    action: str = "deploy",
    result: str = "success",
    *,
    token: str = JENKINS_TOKEN,
    **fields: object,
) -> Response:
    """Report like the pipeline does: an address and image only for a successful deploy."""
    body: dict[str, object] = {
        "project_id": project_id,
        "action": action,
        "result": result,
        "build_number": 1,
    }
    if action == "deploy" and result == "success":
        body |= {"url": URL, "image": IMAGE}
    return await client.post(
        "/internal/deployments", json=body | fields, headers=auth_header(token)
    )


async def _saved(db: AsyncSession) -> Deployment | None:
    db.expire_all()
    return await db.scalar(select(Deployment))


# --- reports from Jenkins ------------------------------------------------------------


@pytest.mark.asyncio
async def test_successful_deploy_is_saved(
    client: AsyncClient,
    fake_github: FakeGitHubClient,
    jenkins: FakeJenkinsClient,
    db_session: AsyncSession,
) -> None:
    _, project = await _project(client, fake_github)
    response = await _report(client, project["id"], build_number=3)
    assert response.status_code == 204, response.text

    saved = await _saved(db_session)
    assert saved is not None
    assert str(saved.project_id) == project["id"]
    assert (saved.status, saved.url, saved.image) == (DeploymentStatus.live, URL, IMAGE)
    assert saved.build_number == 3
    assert saved.deployed_at is not None
    assert saved.last_deploy_failed is False


@pytest.mark.asyncio
async def test_first_deploy_failing_is_saved_so_it_can_be_deleted(
    client: AsyncClient,
    fake_github: FakeGitHubClient,
    jenkins: FakeJenkinsClient,
    db_session: AsyncSession,
) -> None:
    _, project = await _project(client, fake_github)
    assert (await _report(client, project["id"], result="failure")).status_code == 204
    saved = await _saved(db_session)
    assert saved is not None
    assert (saved.status, saved.url) == (DeploymentStatus.failed, None)
    assert saved.last_deploy_failed is False  # there's no older version running


@pytest.mark.asyncio
async def test_failed_update_keeps_the_running_version(
    client: AsyncClient,
    fake_github: FakeGitHubClient,
    jenkins: FakeJenkinsClient,
    db_session: AsyncSession,
) -> None:
    _, project = await _project(client, fake_github)
    await _report(client, project["id"])
    await _report(client, project["id"], result="failure", build_number=2)
    saved = await _saved(db_session)
    assert saved is not None
    assert (saved.status, saved.url, saved.image) == (DeploymentStatus.live, URL, IMAGE)
    assert saved.last_deploy_failed is True

    # Fixed in the next build.
    await _report(client, project["id"], build_number=3, image=f"{IMAGE}1")
    saved = await _saved(db_session)
    assert saved is not None
    assert (saved.last_deploy_failed, saved.image) == (False, f"{IMAGE}1")


@pytest.mark.asyncio
async def test_successful_delete_removes_the_deployment_and_can_repeat(
    client: AsyncClient,
    fake_github: FakeGitHubClient,
    jenkins: FakeJenkinsClient,
    db_session: AsyncSession,
) -> None:
    _, project = await _project(client, fake_github)
    await _report(client, project["id"])
    for _ in range(2):
        assert (await _report(client, project["id"], "delete")).status_code == 204
        assert await _saved(db_session) is None


@pytest.mark.asyncio
async def test_failed_delete_keeps_the_address(
    client: AsyncClient,
    fake_github: FakeGitHubClient,
    jenkins: FakeJenkinsClient,
    db_session: AsyncSession,
) -> None:
    _, project = await _project(client, fake_github)
    await _report(client, project["id"])
    await _report(client, project["id"], "delete", "failure")
    saved = await _saved(db_session)
    assert saved is not None
    assert (saved.status, saved.url) == (DeploymentStatus.delete_failed, URL)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "url",
    [
        "https://evil.example",
        "http://app-hello-world-cunzwc2dla-ew.a.run.app",
        "https://app-other-cunzwc2dla-ew.a.run.app",
        "https://app-hello-world-x.evil.example/.run.app",
        "https://app-hello-world-x.a.run.app.evil.example",
        "https://app-hello-world-x.a.run.app\n",
    ],
)
async def test_only_the_projects_own_address_is_accepted(
    client: AsyncClient,
    fake_github: FakeGitHubClient,
    jenkins: FakeJenkinsClient,
    db_session: AsyncSession,
    url: str,
) -> None:
    _, project = await _project(client, fake_github)
    assert (await _report(client, project["id"], url=url)).status_code == 422
    assert await _saved(db_session) is None


@pytest.mark.asyncio
async def test_successful_deploy_needs_an_address(client: AsyncClient) -> None:
    assert (await _report(client, str(uuid.uuid4()), url=None)).status_code == 422


@pytest.mark.asyncio
async def test_report_for_an_unknown_project(client: AsyncClient) -> None:
    assert (await _report(client, str(uuid.uuid4()))).status_code == 404


@pytest.mark.asyncio
async def test_reports_need_the_jenkins_token(client: AsyncClient) -> None:
    project_id = str(uuid.uuid4())
    assert (await _report(client, project_id, token="wrong")).status_code == 401
    # A user's own login doesn't work here.
    user_token = await register_user(client)
    assert (await _report(client, project_id, token=user_token)).status_code == 401
    assert (await client.post("/internal/deployments", json={})).status_code == 401


@pytest.mark.asyncio
async def test_reports_are_refused_without_a_configured_token(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "devflow_api_token", None)
    assert (await _report(client, str(uuid.uuid4()), token="")).status_code == 503


# --- what the website sees -----------------------------------------------------------


@pytest.mark.asyncio
async def test_project_shows_its_deployment(
    client: AsyncClient, fake_github: FakeGitHubClient, jenkins: FakeJenkinsClient
) -> None:
    token, project = await _project(client, fake_github)
    assert project["deployment"] is None

    await _report(client, project["id"], build_number=3)
    path = f"/projects/{project['id']}"
    shown = (await client.get(path, headers=auth_header(token))).json()["deployment"]
    assert (shown["status"], shown["url"], shown["image"]) == ("live", URL, IMAGE)
    assert (shown["build_number"], shown["last_deploy_failed"]) == (3, False)
    assert shown["deployed_at"] is not None

    # Also in the list, and after a change to the project.
    listed = (await client.get("/projects", headers=auth_header(token))).json()
    assert listed[0]["deployment"] == shown
    updated = await client.patch(path, json={"description": "New"}, headers=auth_header(token))
    assert updated.json()["deployment"] == shown


@pytest.mark.asyncio
async def test_list_deployments_shows_only_deployed_visible_projects(
    client: AsyncClient, fake_github: FakeGitHubClient, jenkins: FakeJenkinsClient
) -> None:
    fake_github.repos.append(make_repo(102, "octocat/not-deployed"))
    token, project = await _project(client, fake_github)
    await client.post(
        "/projects", json={"repo_full_name": "octocat/not-deployed"}, headers=auth_header(token)
    )
    other_token, other = await _project(
        client, fake_github, email="other@example.com", name="other-app"
    )
    await _report(client, project["id"])

    deployments = (await client.get("/deployments", headers=auth_header(token))).json()
    assert [(d["project_id"], d["project_name"], d["url"]) for d in deployments] == [
        (project["id"], "hello-world", URL)
    ]
    assert deployments[0]["owner_id"] == project["owner_id"]
    assert (await client.get("/deployments", headers=auth_header(other_token))).json() == []
    assert (await client.get("/deployments")).status_code == 401


# --- deleting a deployment -----------------------------------------------------------


async def _delete(client: AsyncClient, token: str, project: dict) -> Response:
    return await client.delete(
        f"/projects/{project['id']}/deployment", headers=auth_header(token)
    )


@pytest.mark.asyncio
async def test_delete_runs_the_job_and_ends_with_the_report(
    client: AsyncClient,
    fake_github: FakeGitHubClient,
    jenkins: FakeJenkinsClient,
    db_session: AsyncSession,
) -> None:
    token, project = await _project(client, fake_github)
    await _report(client, project["id"])

    response = await _delete(client, token, project)
    assert response.status_code == 202, response.text
    params = jenkins.params[response.json()["queue_id"]]
    assert params is not None
    assert (params["ACTION"], params["APP_NAME"]) == ("delete", "hello-world")
    assert "<name>ACTION</name>" in jenkins.created_configs["user-apps/python/hello-world"]
    saved = await _saved(db_session)
    assert saved is not None and saved.status is DeploymentStatus.deleting

    # Can be started again, in case the first build died without reporting.
    assert (await _delete(client, token, project)).status_code == 202

    await _report(client, project["id"], "delete", build_number=2)
    assert (await _delete(client, token, project)).status_code == 404


@pytest.mark.asyncio
async def test_deleting_a_private_projects_deployment_needs_no_github(
    client: AsyncClient, fake_github: FakeGitHubClient, jenkins: FakeJenkinsClient
) -> None:
    fake_github.repos = [make_repo(101, "octocat/hello-world", private=True)]
    token, project = await _project(client, fake_github)
    await _report(client, project["id"])
    fake_github.invalid_tokens.add("gho_dev@example.com")

    response = await _delete(client, token, project)
    assert response.status_code == 202, response.text
    assert jenkins.credentials == {}


@pytest.mark.asyncio
async def test_delete_without_jenkins_changes_nothing(
    client: AsyncClient,
    fake_github: FakeGitHubClient,
    jenkins: FakeJenkinsClient,
    db_session: AsyncSession,
) -> None:
    token, project = await _project(client, fake_github)
    await _report(client, project["id"])
    jenkins.unavailable = True
    assert (await _delete(client, token, project)).status_code == 502
    saved = await _saved(db_session)
    assert saved is not None and saved.status is DeploymentStatus.live


@pytest.mark.asyncio
async def test_only_the_owner_can_delete_a_deployment(
    client: AsyncClient,
    fake_github: FakeGitHubClient,
    jenkins: FakeJenkinsClient,
    db_session: AsyncSession,
) -> None:
    _, project = await _project(client, fake_github, company_name="Acme")
    await _report(client, project["id"])
    teammate = await register_user(client, "teammate@example.com")
    assert (await _delete(client, teammate, project)).status_code == 404  # not in the team yet

    await db_session.execute(
        insert(user_teams).values(
            user_id=uuid.UUID(await user_id(client, teammate)),
            team_id=uuid.UUID(project["team_id"]),
        )
    )
    await db_session.commit()
    listed = (await client.get("/deployments", headers=auth_header(teammate))).json()
    assert [d["project_id"] for d in listed] == [project["id"]]
    assert (await _delete(client, teammate, project)).status_code == 403
    assert jenkins.params == {}


@pytest.mark.asyncio
async def test_build_history_tells_deploys_and_deletes_apart(
    client: AsyncClient, fake_github: FakeGitHubClient, jenkins: FakeJenkinsClient
) -> None:
    token, project = await _project(client, fake_github)
    builds = f"/projects/{project['id']}/builds"
    job = "user-apps/python/hello-world"

    deploy = await client.post(builds, headers=auth_header(token))
    jenkins.start(deploy.json()["queue_id"], job)
    await _report(client, project["id"])
    delete = await _delete(client, token, project)
    jenkins.start(delete.json()["queue_id"], job)

    listed = (await client.get(builds, headers=auth_header(token))).json()
    assert [(b["number"], b["action"]) for b in listed] == [(2, "delete"), (1, "deploy")]


# --- changes that would leave an app behind ------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("result", ["success", "failure"])
async def test_deployed_project_cannot_be_deleted_or_renamed(
    client: AsyncClient, fake_github: FakeGitHubClient, jenkins: FakeJenkinsClient, result: str
) -> None:
    token, project = await _project(client, fake_github)
    path, headers = f"/projects/{project['id']}", auth_header(token)
    await client.post(f"{path}/builds", headers=headers)
    await _report(client, project["id"], result=result)

    deleted = await client.delete(path, headers=headers)
    renamed = await client.patch(path, json={"name": "new-name"}, headers=headers)
    assert (deleted.status_code, renamed.status_code) == (409, 409)
    assert "deployment" in deleted.json()["detail"]
    # Nothing was half done.
    assert jenkins.deleted_jobs == [] and jenkins.renames == []
    shown = (await client.get(path, headers=headers)).json()
    assert shown["name"] == "hello-world"
    assert shown["push_builds"] is True
    # Other settings still work.
    same_name = {"name": "hello-world", "port": 3000}
    assert (await client.patch(path, json=same_name, headers=headers)).status_code == 200

    await _report(client, project["id"], "delete")
    assert (
        await client.patch(path, json={"name": "new-name"}, headers=headers)
    ).status_code == 200
    assert (await client.delete(path, headers=headers)).status_code == 204


@pytest.mark.asyncio
async def test_account_deletion_waits_for_deployments_then_frees_the_app_name(
    client: AsyncClient, fake_github: FakeGitHubClient, jenkins: FakeJenkinsClient
) -> None:
    token, project = await _project(client, fake_github)
    await client.post(f"/projects/{project['id']}/builds", headers=auth_header(token))
    await _report(client, project["id"])
    password = {"password": "password1"}

    refused = await client.request(
        "DELETE", "/users/me", json=password, headers=auth_header(token)
    )
    assert refused.status_code == 409
    assert "hello-world" in refused.json()["detail"]
    # Nothing was half done.
    assert jenkins.deleted_jobs == [] and fake_github.revoked_tokens == []
    assert fake_github.webhooks["octocat/hello-world"]

    await _report(client, project["id"], "delete")
    deleted = await client.request(
        "DELETE", "/users/me", json=password, headers=auth_header(token)
    )
    assert deleted.status_code == 204, deleted.text
    assert jenkins.deleted_jobs == ["user-apps/python/hello-world"]
    assert not fake_github.webhooks["octocat/hello-world"]

    # Someone else can now use the name, and build.
    other_token, other = await _project(client, fake_github, email="other@example.com")
    assert other["name"] == "hello-world"
    build = await client.post(f"/projects/{other['id']}/builds", headers=auth_header(other_token))
    assert build.status_code == 202, build.text
