from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.dependencies import CurrentUserDep, get_jte_template_source
from app.core.config import get_settings
from app.integrations.jte import JteTemplateSource
from app.models.project import Pipeline
from app.services.pipeline_catalog import get_catalog

router = APIRouter(prefix="/pipelines", tags=["pipelines"])


class PipelineOption(BaseModel):
    id: Pipeline
    name: str
    description: str
    # False: listed, but its builds can't produce anything yet.
    supported: bool


class PipelineCatalogResponse(BaseModel):
    pipelines: list[PipelineOption]
    # The stages every user-app build runs, read from the JTE template.
    # None when it couldn't be read; template_error says why.
    stages: list[str] | None
    # The template's source, for the form's "Advanced" view.
    template: str | None
    template_error: str | None
    # GitHub's repository language -> the pipeline picked for it by default.
    language_pipelines: dict[str, Pipeline]
    # Apps will be served at <app name>.<apps_domain>; None until deploys exist.
    apps_domain: str | None


@router.get("", response_model=PipelineCatalogResponse)
async def list_pipelines(
    _: CurrentUserDep,
    source: Annotated[JteTemplateSource | None, Depends(get_jte_template_source)],
) -> PipelineCatalogResponse:
    """What a new project can be built with, and the stages its builds run."""
    catalog = await get_catalog(source, get_settings().apps_domain)
    return PipelineCatalogResponse(
        pipelines=[PipelineOption(**vars(p)) for p in catalog.pipelines],
        stages=catalog.stages,
        template=catalog.template,
        template_error=catalog.template_error,
        language_pipelines=catalog.language_pipelines,
        apps_domain=catalog.apps_domain,
    )
