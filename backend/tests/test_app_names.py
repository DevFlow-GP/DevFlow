"""App names: unique across DevFlow, and the name of the project's Jenkins job."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import update

from app.core.database import SessionLocal
from app.models.project import Project
from app.schemas.project import to_app_name
from tests.conftest import auth_header, connect_github, register_user
from tests.fakes import FakeGitHubClient, FakeJenkinsClient, make_build, make_repo


@pytest.fixture
def jenkins(fake_github: FakeGitHubClient, fake_jenkins: FakeJenkinsClient) -> FakeJenkinsClient:
    fake_github.repos = [make_repo(101, "octocat/hello-world"), make_repo(102, "octocat/api")]
    return fake_jenkins


async def _user(client: AsyncClient, fake_github: FakeGitHubClient, email: str = "dev@example.com") -> str:
    token = await register_user(client, email)
    await connect_github(client, fake_github, token, github_token=f"gho_{email}", code=email)
    return token


async def _create(client: AsyncClient, token: str, **payload: object):
    return await client.post(
        "/projects",
        json={"repo_full_name": "octocat/hello-world", **payload},
        headers=auth_header(token),
    )


async def _patch(client: AsyncClient, token: str, project: dict, **fields: object):
    return await client.patch(f"/projects/{project['id']}", json=fields, headers=auth_header(token))


async def _build(client: AsyncClient, token: str, project: dict) -> int:
    response = await client.post(f"/projects/{project['id']}/builds", headers=auth_header(token))
    assert response.status_code == 202, response.text
    return response.json()["queue_id"]


async def _get(client: AsyncClient, token: str, project: dict) -> dict:
    return (await client.get(f"/projects/{project['id']}", headers=auth_header(token))).json()


# --- naming ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("hello-world", "hello-world"),
        ("My_Shop.v2", "my-shop-v2"),
        ("--weird--", "weird"),
        ("___", "app"),
        ("a" * 80, "a" * 45),
    ],
)
def test_to_app_name(text: str, name: str) -> None:
    assert to_app_name(text) == name


@pytest.mark.asyncio
async def test_default_name_is_made_from_the_repo_name(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    fake_github.repos = [make_repo(101, "octocat/My_Shop.v2")]
    token = await _user(client, fake_github)
    response = await _create(client, token, repo_full_name="octocat/My_Shop.v2")
    assert response.status_code == 201, response.text
    assert response.json()["name"] == "my-shop-v2"


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["Website", "my shop", "-shop", "shop-", "a" * 46, "shop.v2", "shop\n"])
async def test_invalid_app_names_are_rejected(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient, name: str
) -> None:
    token = await _user(client, fake_github)
    assert (await _create(client, token, name=name)).status_code == 422


@pytest.mark.asyncio
async def test_longest_allowed_app_name(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    token = await _user(client, fake_github)
    assert (await _create(client, token, name="a" * 45)).status_code == 201


@pytest.mark.asyncio
async def test_names_are_unique_across_users(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    alice = await _user(client, fake_github, "alice@example.com")
    bob = await _user(client, fake_github, "bob@example.com")
    assert (await _create(client, alice)).status_code == 201

    taken = await _create(client, bob)  # defaults to "hello-world" too
    assert taken.status_code == 409
    assert "hello-world" in taken.json()["detail"]
    assert (await _create(client, bob, name="bobs-hello-world")).status_code == 201


@pytest.mark.asyncio
async def test_create_rejects_a_name_jenkins_already_uses(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    jenkins.jobs["user-apps/python/hello-world"] = [make_build(1)]  # made by hand
    token = await _user(client, fake_github)
    response = await _create(client, token)
    assert response.status_code == 409
    assert "user-apps/python/hello-world" in response.json()["detail"]


@pytest.mark.asyncio
async def test_create_works_while_jenkins_is_down(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    token = await _user(client, fake_github)
    jenkins.unavailable = True
    assert (await _create(client, token)).status_code == 201


# --- renaming ----------------------------------------------------------------------


@pytest.mark.asyncio
async def test_renaming_a_built_project_renames_its_job(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    token = await _user(client, fake_github)
    project = (await _create(client, token)).json()
    jenkins.start(await _build(client, token, project), "user-apps/python/hello-world")

    response = await _patch(client, token, project, name="shop")
    assert response.status_code == 200, response.text
    assert response.json()["name"] == "shop"
    assert response.json()["jenkins_job"] == "user-apps/python/shop"
    assert jenkins.renames == [("user-apps/python/hello-world", "shop")]
    # The build history moved with the job.
    builds = await client.get(f"/projects/{project['id']}/builds", headers=auth_header(token))
    assert [b["number"] for b in builds.json()] == [1]


@pytest.mark.asyncio
async def test_renaming_a_never_built_project_only_checks_jenkins(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    token = await _user(client, fake_github)
    project = (await _create(client, token)).json()

    response = await _patch(client, token, project, name="shop")
    assert response.status_code == 200, response.text
    assert response.json()["jenkins_job"] is None
    assert jenkins.renames == []

    await _build(client, token, response.json())
    assert "user-apps/python/shop" in jenkins.jobs


@pytest.mark.asyncio
async def test_rename_to_a_name_jenkins_already_uses_is_rejected(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    token = await _user(client, fake_github)
    project = (await _create(client, token)).json()
    await _build(client, token, project)
    jenkins.jobs["user-apps/python/shop"] = []  # someone else's job

    response = await _patch(client, token, project, name="shop")
    assert response.status_code == 409
    assert "user-apps/python/shop" in response.json()["detail"]
    unchanged = await _get(client, token, project)
    assert unchanged["name"] == "hello-world"
    assert unchanged["jenkins_job"] == "user-apps/python/hello-world"
    assert jenkins.renames == []


@pytest.mark.asyncio
async def test_rename_to_another_projects_name_is_rejected(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    token = await _user(client, fake_github)
    project = (await _create(client, token)).json()
    await _create(client, token, repo_full_name="octocat/api")

    response = await _patch(client, token, project, name="api")
    assert response.status_code == 409
    assert (await _get(client, token, project))["name"] == "hello-world"


@pytest.mark.asyncio
async def test_rename_while_jenkins_is_down_is_rejected(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    token = await _user(client, fake_github)
    project = (await _create(client, token)).json()
    await _build(client, token, project)
    jenkins.unavailable = True

    response = await _patch(client, token, project, name="shop")
    assert response.status_code == 502
    jenkins.unavailable = False
    assert (await _get(client, token, project))["name"] == "hello-world"


@pytest.mark.asyncio
async def test_rename_with_a_new_pipeline_replaces_the_job(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    token = await _user(client, fake_github)
    project = (await _create(client, token)).json()
    await _build(client, token, project)

    response = await _patch(client, token, project, name="shop", pipeline="dockerfile")
    assert response.status_code == 200, response.text
    assert response.json()["jenkins_job"] is None
    assert jenkins.deleted_jobs == ["user-apps/python/hello-world"]
    await _build(client, token, response.json())
    assert "user-apps/dockerfile/shop" in jenkins.jobs


# --- jobs on build -------------------------------------------------------------------


@pytest.mark.asyncio
async def test_job_named_after_the_project_id_is_renamed_on_the_next_build(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    """Jobs made before app names were named after the project id."""
    token = await _user(client, fake_github)
    project = (await _create(client, token)).json()
    old_job = f"user-apps/python/{project['id']}"
    jenkins.jobs[old_job] = [make_build(1)]
    async with SessionLocal() as session:
        await session.execute(
            update(Project).where(Project.id == uuid.UUID(project["id"])).values(jenkins_job=old_job)
        )
        await session.commit()

    await _build(client, token, project)
    assert jenkins.renames == [(old_job, "hello-world")]
    assert "user-apps/python/hello-world" in jenkins.config_updates
    assert (await _get(client, token, project))["jenkins_job"] == "user-apps/python/hello-world"


@pytest.mark.asyncio
async def test_build_refuses_a_job_with_the_app_name_that_isnt_the_projects(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    token = await _user(client, fake_github)
    project = (await _create(client, token)).json()
    jenkins.jobs["user-apps/python/hello-world"] = []  # appeared after the project was created

    response = await client.post(f"/projects/{project['id']}/builds", headers=auth_header(token))
    assert response.status_code == 409
    assert jenkins.queue == {}


@pytest.mark.asyncio
async def test_existing_job_gets_the_current_config_on_every_build(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    token = await _user(client, fake_github)
    project = (await _create(client, token)).json()
    await _build(client, token, project)
    await _build(client, token, project)
    assert jenkins.create_calls == ["user-apps/python/hello-world"]
    assert jenkins.config_updates == ["user-apps/python/hello-world"]


@pytest.mark.asyncio
async def test_start_command_and_port_are_sent_when_set(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    token = await _user(client, fake_github)
    created = await _create(
        client, token, start_command="  uvicorn main:app --host 0.0.0.0 --port $PORT  ", port=9000
    )
    project = created.json()
    assert project["start_command"] == "uvicorn main:app --host 0.0.0.0 --port $PORT"
    assert project["port"] == 9000

    queue_id = await _build(client, token, project)
    assert jenkins.params[queue_id]["START_COMMAND"] == "uvicorn main:app --host 0.0.0.0 --port $PORT"
    assert jenkins.params[queue_id]["PORT"] == "9000"

    cleared = await _patch(client, token, project, start_command="   ", port=None)
    assert cleared.json()["start_command"] is None
    assert cleared.json()["port"] is None
    queue_id = await _build(client, token, project)
    assert "START_COMMAND" not in jenkins.params[queue_id]
    assert "PORT" not in jenkins.params[queue_id]


@pytest.mark.asyncio
async def test_start_command_must_be_one_line(
    client: AsyncClient, jenkins: FakeJenkinsClient, fake_github: FakeGitHubClient
) -> None:
    token = await _user(client, fake_github)
    assert (await _create(client, token, start_command="a\nb")).status_code == 422
