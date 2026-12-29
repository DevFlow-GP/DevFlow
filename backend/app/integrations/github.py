"""Thin async client for the GitHub OAuth flow and REST API.

Raises GitHubError subclasses only; mapping them to HTTP responses is the
service layer's job. Tokens are never logged.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import quote, urlencode

import httpx

GITHUB_OAUTH_URL = "https://github.com/login/oauth"
GITHUB_API_URL = "https://api.github.com"
_TIMEOUT = httpx.Timeout(10.0)


class GitHubError(Exception):
    """GitHub was unreachable or answered unexpectedly."""


class GitHubAuthError(GitHubError):
    """The user's token is invalid, expired or revoked (HTTP 401)."""


class GitHubOAuthError(GitHubError):
    """The OAuth code exchange was rejected (e.g. code expired or reused)."""


@dataclass(frozen=True)
class GitHubToken:
    access_token: str
    scopes: frozenset[str]


@dataclass(frozen=True)
class GitHubUser:
    id: int
    login: str


@dataclass(frozen=True)
class GitHubRepo:
    id: int
    name: str
    full_name: str
    private: bool
    html_url: str
    default_branch: str
    description: str | None
    language: str | None
    updated_at: datetime | None

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> "GitHubRepo":
        updated_at = data.get("updated_at")
        return cls(
            id=data["id"],
            name=data["name"],
            full_name=data["full_name"],
            private=data["private"],
            html_url=data["html_url"],
            default_branch=data.get("default_branch") or "main",
            description=data.get("description"),
            language=data.get("language"),
            updated_at=datetime.fromisoformat(updated_at) if updated_at else None,
        )


@dataclass(frozen=True)
class GitHubRepoPage:
    repos: list[GitHubRepo]
    has_next: bool


@dataclass(frozen=True)
class GitHubBranch:
    name: str
    protected: bool

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> "GitHubBranch":
        return cls(name=data["name"], protected=data.get("protected", False))


@dataclass(frozen=True)
class GitHubBranchPage:
    branches: list[GitHubBranch]
    has_next: bool


class GitHubClient:
    def __init__(self, *, client_id: str, client_secret: str, redirect_uri: str) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._redirect_uri = redirect_uri

    def authorization_url(self, *, scope: str, state: str) -> str:
        query = urlencode(
            {
                "client_id": self._client_id,
                "redirect_uri": self._redirect_uri,
                "scope": scope,
                "state": state,
                # Always ask which GitHub account to use. Otherwise GitHub silently
                # picks the one signed in on this browser, which may belong to
                # whoever used DevFlow here before.
                "prompt": "select_account",
            }
        )
        return f"{GITHUB_OAUTH_URL}/authorize?{query}"

    async def exchange_code(self, code: str) -> GitHubToken:
        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
                response = await client.post(
                    f"{GITHUB_OAUTH_URL}/access_token",
                    data={
                        "client_id": self._client_id,
                        "client_secret": self._client_secret,
                        "code": code,
                        "redirect_uri": self._redirect_uri,
                    },
                    headers={"Accept": "application/json"},
                )
        except httpx.HTTPError as exc:
            raise GitHubError("Could not reach GitHub") from exc

        if response.status_code != 200:
            raise GitHubError(f"Token exchange failed with HTTP {response.status_code}")
        data = response.json()
        # GitHub reports a bad/expired code as HTTP 200 with an "error" field.
        if "error" in data or "access_token" not in data:
            raise GitHubOAuthError(data.get("error", "missing_access_token"))
        scopes = frozenset(s for s in data.get("scope", "").split(",") if s)
        return GitHubToken(access_token=data["access_token"], scopes=scopes)

    async def get_user(self, token: str) -> GitHubUser:
        response = await self._api("GET", "/user", token=token)
        self._expect_ok(response)
        data = response.json()
        return GitHubUser(id=data["id"], login=data["login"])

    async def list_repos(
        self,
        token: str,
        *,
        visibility: str,
        page: int,
        per_page: int,
    ) -> GitHubRepoPage:
        response = await self._api(
            "GET",
            "/user/repos",
            token=token,
            params={
                "visibility": visibility,
                "sort": "updated",
                "page": page,
                "per_page": per_page,
            },
        )
        self._expect_ok(response)
        return GitHubRepoPage(
            repos=[GitHubRepo.from_api(item) for item in response.json()],
            has_next="next" in response.links,
        )

    async def get_repo(self, token: str, full_name: str) -> GitHubRepo | None:
        """None if the repo doesn't exist or the token can't see it."""
        response = await self._api("GET", f"/repos/{full_name}", token=token)
        if response.status_code == 404:
            return None
        self._expect_ok(response)
        return GitHubRepo.from_api(response.json())

    async def list_branches(
        self,
        token: str,
        full_name: str,
        *,
        page: int,
        per_page: int,
    ) -> GitHubBranchPage | None:
        """None if the repo doesn't exist or the token can't see it."""
        response = await self._api(
            "GET",
            f"/repos/{full_name}/branches",
            token=token,
            params={"page": page, "per_page": per_page},
        )
        if response.status_code == 404:
            return None
        self._expect_ok(response)
        return GitHubBranchPage(
            branches=[GitHubBranch.from_api(item) for item in response.json()],
            has_next="next" in response.links,
        )

    async def get_branch(self, token: str, full_name: str, branch: str) -> GitHubBranch | None:
        """None if the branch (or repo) doesn't exist, or the token can't see it."""
        response = await self._api(
            "GET",
            # Slashes stay as-is: GitHub expects "feature/x" literally in the path.
            f"/repos/{full_name}/branches/{quote(branch, safe='/')}",
            token=token,
        )
        # 301: the branch was renamed. Treat the old name as gone so the user
        # picks the current one instead of us silently following it.
        if response.status_code in (301, 404):
            return None
        self._expect_ok(response)
        return GitHubBranch.from_api(response.json())

    async def put_push_webhook(
        self,
        token: str,
        full_name: str,
        *,
        url: str,
        secret: str,
        webhook_id: int | None = None,
    ) -> int | None:
        """Have GitHub call `url` on every push to the repo; returns the webhook's id.

        Updates webhook `webhook_id`, or one that already calls `url`, instead of
        adding a second one. None if the token may not manage the repo's webhooks.
        """
        hooks = f"/repos/{full_name}/hooks"
        body = {
            "active": True,
            "events": ["push"],
            "config": {"url": url, "content_type": "json", "secret": secret, "insecure_ssl": "0"},
        }
        if webhook_id is not None:
            response = await self._api("PATCH", f"{hooks}/{webhook_id}", token=token, json=body)
            if response.status_code == 200:
                return webhook_id
            # 404: someone deleted it on GitHub; look for another or add a new one.
            if response.status_code != 404:
                return self._webhook_id(response)

        response = await self._api("GET", hooks, token=token, params={"per_page": 100})
        if response.status_code in (403, 404):
            return None
        self._expect_ok(response)
        for hook in response.json():
            if hook.get("config", {}).get("url") == url:
                response = await self._api("PATCH", f"{hooks}/{hook['id']}", token=token, json=body)
                return self._webhook_id(response)
        response = await self._api("POST", hooks, token=token, json={"name": "web", **body})
        return self._webhook_id(response)

    @staticmethod
    def _webhook_id(response: httpx.Response) -> int | None:
        if response.status_code in (403, 404):
            return None
        if response.status_code not in (200, 201):
            raise GitHubError(f"Saving a webhook returned HTTP {response.status_code}")
        return response.json()["id"]

    async def delete_webhook(self, token: str, full_name: str, webhook_id: int) -> None:
        """A webhook that's already gone counts as deleted."""
        response = await self._api("DELETE", f"/repos/{full_name}/hooks/{webhook_id}", token=token)
        if response.status_code not in (204, 404):
            raise GitHubError(f"Deleting a webhook returned HTTP {response.status_code}")

    async def revoke_grant(self, token: str) -> None:
        """Revoke DevFlow's whole authorization for this user (all their tokens)."""
        await self._revoke("grant", token)

    async def revoke_token(self, token: str) -> None:
        """Revoke only this token; the GitHub user's other tokens keep working."""
        await self._revoke("token", token)

    async def _revoke(self, what: str, token: str) -> None:
        response = await self._api(
            "DELETE",
            f"/applications/{self._client_id}/{what}",
            auth=(self._client_id, self._client_secret),
            json={"access_token": token},
        )
        # 404/422: already revoked on GitHub's side, which is what we wanted anyway.
        if response.status_code not in (204, 404, 422):
            raise GitHubError(f"Revoking the {what} failed with HTTP {response.status_code}")

    async def _api(
        self,
        method: str,
        path: str,
        *,
        token: str | None = None,
        **kwargs: Any,
    ) -> httpx.Response:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "DevFlow",
        }
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        try:
            async with httpx.AsyncClient(base_url=GITHUB_API_URL, timeout=_TIMEOUT) as client:
                response = await client.request(method, path, headers=headers, **kwargs)
        except httpx.HTTPError as exc:
            raise GitHubError("Could not reach GitHub") from exc
        if response.status_code == 401 and token is not None:
            raise GitHubAuthError()
        return response

    @staticmethod
    def _expect_ok(response: httpx.Response) -> None:
        if response.status_code != 200:
            raise GitHubError(f"GitHub API returned HTTP {response.status_code}")
