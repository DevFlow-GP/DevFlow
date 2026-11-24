"""What the New Project form offers: the pipelines (JTE templates) and the
stages their builds run.

The stages and the template text come from the JTE repo itself (see
app/integrations/jte.py). What a pipeline is called, and whether its JTE
libraries are implemented yet, isn't anywhere DevFlow could read it, so it
is listed here: update it when a template's libraries are finished.
"""

from dataclasses import dataclass

from app.integrations.jte import JteTemplateError, JteTemplateSource, parse_stages
from app.models.project import Pipeline
from app.services.jenkins_jobs import LANGUAGE_PIPELINES


@dataclass(frozen=True)
class PipelineInfo:
    id: Pipeline
    name: str
    description: str
    # False: the JTE libraries behind it are still stubs, so its builds do nothing.
    supported: bool


PIPELINES: list[PipelineInfo] = [
    PipelineInfo(
        id=Pipeline.python,
        name="Python",
        description=(
            "pip, Poetry, Pipenv or uv. Lints with ruff, tests with pytest, then builds an "
            "image from the repo's Dockerfile, or DevFlow's Python one if it has none."
        ),
        supported=True,
    ),
    PipelineInfo(
        id=Pipeline.dockerfile,
        name="Custom Dockerfile",
        description=(
            "Builds the image from the repo's own Dockerfile; installing, linting and "
            "testing are up to the Dockerfile."
        ),
        supported=True,
    ),
    PipelineInfo(
        id=Pipeline.node,
        name="Node.js",
        description="Coming soon: the Node.js pipeline steps aren't implemented yet.",
        supported=False,
    ),
    PipelineInfo(
        id=Pipeline.go,
        name="Go",
        description="Coming soon: the Go pipeline steps aren't implemented yet.",
        supported=False,
    ),
]


@dataclass(frozen=True)
class PipelineCatalog:
    pipelines: list[PipelineInfo]
    # None when the template couldn't be read; `template_error` says why.
    stages: list[str] | None
    template: str | None
    template_error: str | None
    language_pipelines: dict[str, Pipeline]
    apps_domain: str | None


async def get_catalog(source: JteTemplateSource | None, apps_domain: str | None) -> PipelineCatalog:
    template: str | None = None
    error: str | None = None
    if source is None:
        error = "The pipeline template isn't configured on this server (JTE_TEMPLATE_URL)."
    else:
        try:
            template = await source.get_template()
        except JteTemplateError as exc:
            error = str(exc)
    return PipelineCatalog(
        pipelines=PIPELINES,
        stages=parse_stages(template) if template is not None else None,
        template=template,
        template_error=error,
        language_pipelines=dict(LANGUAGE_PIPELINES),
        apps_domain=apps_domain,
    )
