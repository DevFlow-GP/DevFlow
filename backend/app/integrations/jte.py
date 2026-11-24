"""Reads the JTE pipeline template that builds user apps, so DevFlow can show
the stages a project's builds will run without keeping its own copy of them.

The template (pipeline_templates/user_apps/Jenkinsfile in the JTE repo) is
fetched from JTE_TEMPLATE_URL, e.g. its raw.githubusercontent.com URL on the
branch Jenkins uses, and cached for a few minutes.
"""

import re
import time

import httpx

_TIMEOUT = httpx.Timeout(5.0)
CACHE_SECONDS = 300

# devflow_stage('Build') { ... } -> "Build"
_STAGE_CALL = re.compile(r"""\bdevflow_stage\s*\(\s*(['"])(.+?)\1""")
_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)


class JteTemplateError(Exception):
    """The template couldn't be fetched."""


def parse_stages(jenkinsfile: str) -> list[str]:
    """Names of the devflow_stage calls in the template, in order, skipping
    commented-out code. Stages behind an `if` are included: they may run."""
    code = _BLOCK_COMMENT.sub("", jenkinsfile)
    stages: list[str] = []
    for line in code.splitlines():
        if line.lstrip().startswith("//"):
            continue
        for match in _STAGE_CALL.finditer(line):
            if match.group(2) not in stages:
                stages.append(match.group(2))
    return stages


class JteTemplateSource:
    """Overridden with a fake in tests."""

    _cache: dict[str, tuple[float, str]] = {}

    def __init__(self, url: str) -> None:
        self._url = url

    async def get_template(self) -> str:
        cached = self._cache.get(self._url)
        if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
            return cached[1]
        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
                response = await client.get(self._url)
        except httpx.HTTPError as exc:
            raise JteTemplateError("Could not reach the pipeline template") from exc
        if response.status_code != 200:
            raise JteTemplateError(f"Fetching the pipeline template returned HTTP {response.status_code}")
        self._cache[self._url] = (time.monotonic(), response.text)
        return response.text
