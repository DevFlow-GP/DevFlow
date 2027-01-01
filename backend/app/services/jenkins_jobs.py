"""The Jenkins jobs DevFlow creates and owns: one per project.

Each job lives in the folder of its JTE template, user-apps/<pipeline>, which
supplies the pipeline; the job itself only declares the build parameters.
The job is named after the project's app name, which is unique across DevFlow.

Job parameters (the contract with the JTE templates, see the JTE repo's
pipeline_templates/user_apps/pipeline_config.groovy):

    GIT_REPO_URL        repo to check out
    GIT_BRANCH          branch to build
    GIT_CREDENTIALS_ID  Jenkins credential to clone a private repo (else empty)
    APP_NAME            the project's app name: image tag, later hostname
    DEVFLOW_PROJECT_ID  projects.id, for reporting back to DevFlow
    START_COMMAND       how the container starts the app (else detected)
    PORT                port the app listens on (else 8000)
    ACTION              "deploy", or "delete" to remove the app from Cloud Run and its images

Planned: DEPLOY_ENV, DEVFLOW_RUN_ID,
DEVFLOW_MODULES.
"""

import uuid
from typing import Literal
from xml.sax.saxutils import escape

from app.models.project import Pipeline, Project

JOBS_ROOT = "user-apps"

# What a build does: the ACTION parameter.
BuildAction = Literal["deploy", "delete"]

# GitHub's `language` for a repository -> the template that builds it.
LANGUAGE_PIPELINES = {
    "Python": Pipeline.python,
    "JavaScript": Pipeline.node,
    "TypeScript": Pipeline.node,
    "Go": Pipeline.go,
}

# (name, default value) of every parameter a DevFlow job declares.
JOB_PARAMETERS: list[tuple[str, str]] = [
    ("GIT_REPO_URL", ""),
    ("GIT_BRANCH", "main"),
    ("GIT_CREDENTIALS_ID", ""),
    ("APP_NAME", ""),
    ("DEVFLOW_PROJECT_ID", ""),
    ("START_COMMAND", ""),
    ("PORT", "8000"),
    ("ACTION", "deploy"),
]


def pipeline_for_language(language: str | None) -> Pipeline:
    """Anything else (or no detected language) builds from the repo's Dockerfile."""
    return LANGUAGE_PIPELINES.get(language or "", Pipeline.dockerfile)


def job_name(project: Project, *, name: str | None = None, pipeline: Pipeline | None = None) -> str:
    """e.g. user-apps/python/my-shop

    `name` / `pipeline` override the project's, to ask where the job of a
    pending rename or pipeline change would live.
    """
    return f"{JOBS_ROOT}/{(pipeline or project.pipeline).value}/{name or project.name}"


def ownership_marker(project_id: uuid.UUID) -> str:
    """Written into the job's description; how DevFlow recognizes its own jobs."""
    return f"[devflow-project:{project_id}]"


def is_project_job(job: str, description: str, project: Project) -> bool:
    """Whether `job` (which exists, with `description`) is this project's job.

    Jobs created before jobs were named after the app have no marker yet;
    they were named after the project id instead.
    """
    if ownership_marker(project.id) in description:
        return True
    return job.startswith(f"{JOBS_ROOT}/") and job.rsplit("/", 1)[-1] == str(project.id)


def job_config_xml(project: Project) -> str:
    """config.xml of the project's job: a JTE ad-hoc pipeline (the folder's
    template applies) with JOB_PARAMETERS. One build per project at a time."""
    description = (
        f"Managed by DevFlow for project {project.name} {ownership_marker(project.id)}. "
        "Changes here are overwritten."
    )
    parameters = "\n".join(
        "        <hudson.model.StringParameterDefinition>"
        f"<name>{name}</name><defaultValue>{escape(default)}</defaultValue><trim>true</trim>"
        "</hudson.model.StringParameterDefinition>"
        for name, default in JOB_PARAMETERS
    )
    return f"""<?xml version='1.1' encoding='UTF-8'?>
<flow-definition plugin="workflow-job">
  <description>{escape(description)}</description>
  <keepDependencies>false</keepDependencies>
  <properties>
    <org.jenkinsci.plugins.workflow.job.properties.DisableConcurrentBuildsJobProperty/>
    <jenkins.model.BuildDiscarderProperty>
      <strategy class="hudson.tasks.LogRotator">
        <numToKeep>50</numToKeep><daysToKeep>-1</daysToKeep>
        <artifactDaysToKeep>-1</artifactDaysToKeep><artifactNumToKeep>-1</artifactNumToKeep>
      </strategy>
    </jenkins.model.BuildDiscarderProperty>
    <hudson.model.ParametersDefinitionProperty>
      <parameterDefinitions>
{parameters}
      </parameterDefinitions>
    </hudson.model.ParametersDefinitionProperty>
  </properties>
  <definition class="org.boozallen.plugins.jte.job.AdHocTemplateFlowDefinition" plugin="templating-engine">
    <configProvider class="org.boozallen.plugins.jte.job.ConsoleAdHocTemplateFlowDefinitionConfiguration">
      <pipelineConfig><providePipelineConfig>false</providePipelineConfig></pipelineConfig>
      <defaultTemplate><provideDefaultTemplate>false</provideDefaultTemplate></defaultTemplate>
    </configProvider>
  </definition>
  <triggers/>
  <disabled>false</disabled>
</flow-definition>
"""
