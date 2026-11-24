from collections.abc import Iterator

import pytest
from httpx import AsyncClient

from app.api.dependencies import get_jte_template_source
from app.integrations.jte import parse_stages
from app.main import app
from tests.conftest import auth_header, register_user
from tests.fakes import FakeJteTemplateSource

TEMPLATE = """\
// node {
//     devflow_stage('Old') { }
// }
/*
   devflow_stage('Also old') { }
*/
node {
    devflow_stage('Checkout') {
        env.GIT_COMMIT = git_checkout().GIT_COMMIT
    }
    devflow_stage("Lint") { lint() }
    devflow_stage('Build') {
        install_dependencies()
    }
    if (has_tests()) {
        devflow_stage('Test') { unit_test() }
    }
    // TODO Security Scan
    devflow_stage('Package') {
        registry_login { package_image() }
    }
}
"""


@pytest.fixture
def template_source() -> Iterator[FakeJteTemplateSource]:
    fake = FakeJteTemplateSource(TEMPLATE)
    app.dependency_overrides[get_jte_template_source] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_jte_template_source, None)


def test_parse_stages_skips_commented_out_code() -> None:
    assert parse_stages(TEMPLATE) == ["Checkout", "Lint", "Build", "Test", "Package"]


@pytest.mark.asyncio
async def test_catalog_lists_pipelines_and_the_templates_stages(
    client: AsyncClient, template_source: FakeJteTemplateSource
) -> None:
    token = await register_user(client)
    response = await client.get("/pipelines", headers=auth_header(token))
    assert response.status_code == 200
    body = response.json()
    assert body["stages"] == ["Checkout", "Lint", "Build", "Test", "Package"]
    assert body["template"] == TEMPLATE
    assert body["template_error"] is None
    assert body["language_pipelines"]["Python"] == "python"
    supported = {p["id"]: p["supported"] for p in body["pipelines"]}
    assert supported == {"python": True, "dockerfile": True, "node": False, "go": False}


@pytest.mark.asyncio
async def test_catalog_without_the_template_says_why(
    client: AsyncClient, template_source: FakeJteTemplateSource
) -> None:
    template_source.template = None
    token = await register_user(client)
    body = (await client.get("/pipelines", headers=auth_header(token))).json()
    assert body["stages"] is None
    assert body["template"] is None
    assert "Could not reach" in body["template_error"]
    assert len(body["pipelines"]) == 4


@pytest.mark.asyncio
async def test_catalog_when_not_configured(client: AsyncClient) -> None:
    token = await register_user(client)
    body = (await client.get("/pipelines", headers=auth_header(token))).json()
    assert body["stages"] is None
    assert "JTE_TEMPLATE_URL" in body["template_error"]


@pytest.mark.asyncio
async def test_catalog_requires_login(client: AsyncClient) -> None:
    assert (await client.get("/pipelines")).status_code == 401
