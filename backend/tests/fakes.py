import re
from datetime import datetime, timezone
from urllib.parse import unquote

from app.integrations.email import EmailMessage, EmailSender
from app.integrations.github import (
    GitHubAuthError,
    GitHubBranch,
    GitHubBranchPage,
    GitHubClient,
    GitHubOAuthError,
    GitHubRepo,
    GitHubRepoPage,
    GitHubToken,
    GitHubUser,
)
from app.integrations.jenkins import (
    JenkinsBuild,
    JenkinsClient,
    JenkinsError,
    JenkinsQueueItem,
    job_path,
)


def make_repo(
    repo_id: int,
    full_name: str,
    *,
    private: bool = False,
    description: str | None = None,
    language: str | None = "Python",
) -> GitHubRepo:
    return GitHubRepo(
        id=repo_id,
        name=full_name.split("/")[1],
        full_name=full_name,
        private=private,
        html_url=f"https://github.com/{full_name}",
        default_branch="main",
        description=description,
        language=language,
        updated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )


class FakeGitHubClient(GitHubClient):
    """In-memory GitHub that mimics scope rules: a token without `repo` can't
    see private repositories."""

    def __init__(self) -> None:
        super().__init__(
            client_id="test-client-id",
            client_secret="test-client-secret",
            redirect_uri="http://testserver/github/callback",
        )
        self._codes: dict[str, GitHubToken] = {}
        self._users: dict[str, GitHubUser] = {}
        self._token_scopes: dict[str, frozenset[str]] = {}
        self.repos: list[GitHubRepo] = []
        # Branch names per repo full_name; repos not listed have only their default branch.
        self.branches: dict[str, list[str]] = {}
        self.invalid_tokens: set[str] = set()
        self.revoked_tokens: list[str] = []  # whole grant revoked
        self.singly_revoked_tokens: list[str] = []  # only that token revoked
        self.list_visibilities: list[str] = []
        # Webhooks per repo full_name: id -> the URL it calls.
        self.webhooks: dict[str, dict[int, str]] = {}
        self.webhooks_allowed = True  # False: the user isn't an admin of the repo
        self._next_webhook_id = 1

    def authorize(
        self,
        code: str,
        *,
        token: str,
        scopes: set[str],
        login: str = "octocat",
        github_user_id: int = 583231,
    ) -> None:
        """Pretend the user approved on GitHub, which will redirect with `code`."""
        self._codes[code] = GitHubToken(access_token=token, scopes=frozenset(scopes))
        self._users[token] = GitHubUser(id=github_user_id, login=login)
        self._token_scopes[token] = frozenset(scopes)

    async def exchange_code(self, code: str) -> GitHubToken:
        if code not in self._codes:
            raise GitHubOAuthError("bad_verification_code")
        return self._codes.pop(code)  # codes are single-use, like on GitHub

    async def get_user(self, token: str) -> GitHubUser:
        self._check(token)
        return self._users[token]

    async def list_repos(
        self,
        token: str,
        *,
        visibility: str,
        page: int,
        per_page: int,
    ) -> GitHubRepoPage:
        self._check(token)
        self.list_visibilities.append(visibility)
        visible = [
            repo
            for repo in self.repos
            if (visibility == "all" or not repo.private) and self._can_see(token, repo)
        ]
        start = (page - 1) * per_page
        return GitHubRepoPage(
            repos=visible[start : start + per_page],
            has_next=len(visible) > start + per_page,
        )

    async def get_repo(self, token: str, full_name: str) -> GitHubRepo | None:
        self._check(token)
        for repo in self.repos:
            if repo.full_name.lower() == full_name.lower() and self._can_see(token, repo):
                return repo
        return None

    async def list_branches(
        self,
        token: str,
        full_name: str,
        *,
        page: int,
        per_page: int,
    ) -> GitHubBranchPage | None:
        repo = await self.get_repo(token, full_name)
        if repo is None:
            return None
        names = self._branch_names(repo)
        start = (page - 1) * per_page
        return GitHubBranchPage(
            branches=[
                GitHubBranch(name=name, protected=name == repo.default_branch)
                for name in names[start : start + per_page]
            ],
            has_next=len(names) > start + per_page,
        )

    async def get_branch(self, token: str, full_name: str, branch: str) -> GitHubBranch | None:
        repo = await self.get_repo(token, full_name)
        if repo is None or branch not in self._branch_names(repo):
            return None
        return GitHubBranch(name=branch, protected=branch == repo.default_branch)

    async def put_push_webhook(
        self,
        token: str,
        full_name: str,
        *,
        url: str,
        secret: str,
        webhook_id: int | None = None,
    ) -> int | None:
        self._check(token)
        if not self.webhooks_allowed:
            return None
        hooks = self.webhooks.setdefault(full_name, {})
        if webhook_id not in hooks:
            webhook_id = next((id_ for id_, hook_url in hooks.items() if hook_url == url), None)
        if webhook_id is None:
            webhook_id = self._next_webhook_id
            self._next_webhook_id += 1
        hooks[webhook_id] = url
        return webhook_id

    async def delete_webhook(self, token: str, full_name: str, webhook_id: int) -> None:
        self._check(token)
        self.webhooks.get(full_name, {}).pop(webhook_id, None)

    async def revoke_grant(self, token: str) -> None:
        self.revoked_tokens.append(token)
        # Like GitHub: every token of that GitHub account stops working.
        owner = self._users[token].id
        self.invalid_tokens |= {t for t, user in self._users.items() if user.id == owner}

    async def revoke_token(self, token: str) -> None:
        self.singly_revoked_tokens.append(token)
        self.invalid_tokens.add(token)

    def _check(self, token: str) -> None:
        if token in self.invalid_tokens:
            raise GitHubAuthError()

    def _branch_names(self, repo: GitHubRepo) -> list[str]:
        return self.branches.get(repo.full_name, [repo.default_branch])

    def _can_see(self, token: str, repo: GitHubRepo) -> bool:
        return not repo.private or "repo" in self._token_scopes.get(token, frozenset())


class FakeEmailSender(EmailSender):
    """Keeps sent emails in memory instead of sending them."""

    def __init__(self) -> None:
        self.sent: list[EmailMessage] = []

    async def send(self, message: EmailMessage) -> None:
        self.sent.append(message)

    def to(self, address: str) -> list[EmailMessage]:
        return [message for message in self.sent if message.to == address]


def link_token(message: EmailMessage) -> str:
    """The `token` query parameter of the link in an email body."""
    match = re.search(r"[?&]token=([^\s&]+)", message.body)
    assert match, f"no link token in email {message.subject!r}"
    return unquote(match.group(1))


def make_build(
    number: int, result: str | None = "SUCCESS", *, action: str = "deploy"
) -> JenkinsBuild:
    return JenkinsBuild(
        number=number,
        result=result,
        building=result is None,
        started_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        duration_ms=0 if result is None else 42_000,
        url=f"http://jenkins.test/job/my-app/{number}/",
        action=action,
    )


class FakeJenkinsClient(JenkinsClient):
    """In-memory Jenkins. Triggered builds wait in the queue until the test
    calls start(), like a build waiting for a free executor."""

    def __init__(self) -> None:
        super().__init__(url="http://jenkins.test", user="devflow", token="test-token")
        # Builds per job name, newest first; a job not listed here doesn't exist.
        self.jobs: dict[str, list[JenkinsBuild]] = {}
        self.logs: dict[tuple[str, int], str] = {}
        self.queue: dict[int, JenkinsQueueItem] = {}
        self.unavailable = False
        # The parameters each queued item was triggered with.
        self.params: dict[int, dict[str, str] | None] = {}
        # Stored credentials: id -> (username, password).
        self.credentials: dict[str, tuple[str, str]] = {}
        # Folders that exist (one per JTE template); jobs can only be created in these.
        self.folders: set[str] = {
            "user-apps/python",
            "user-apps/node",
            "user-apps/go",
            "user-apps/dockerfile",
        }
        self.created_configs: dict[str, str] = {}
        # Every create_job call, including ones for a missing folder.
        self.create_calls: list[str] = []
        self.deleted_jobs: list[str] = []
        self.config_updates: list[str] = []
        # (old job, new short name) per rename_job call.
        self.renames: list[tuple[str, str]] = []
        self._next_queue_id = 1

    def start(self, queue_id: int, job: str) -> int:
        """An executor picks the queued item up; returns the new build number."""
        number = (self.jobs[job][0].number + 1) if self.jobs[job] else 1
        action = (self.params[queue_id] or {}).get("ACTION", "deploy")
        self.jobs[job].insert(0, make_build(number, result=None, action=action))
        item = self.queue[queue_id]
        self.queue[queue_id] = JenkinsQueueItem(
            id=item.id, job_path=item.job_path, cancelled=False, build_number=number, why=None
        )
        return number

    async def trigger_build(
        self, job: str, params: dict[str, str] | None = None
    ) -> int | None:
        self._check()
        if job not in self.jobs:
            return None
        queue_id = self._next_queue_id
        self._next_queue_id += 1
        self.params[queue_id] = params
        self.queue[queue_id] = JenkinsQueueItem(
            id=queue_id,
            job_path=job_path(job),
            cancelled=False,
            build_number=None,
            why="Waiting for next available executor",
        )
        return queue_id

    async def get_queue_item(self, queue_id: int) -> JenkinsQueueItem | None:
        self._check()
        return self.queue.get(queue_id)

    async def list_builds(self, job: str, *, limit: int) -> list[JenkinsBuild] | None:
        self._check()
        builds = self.jobs.get(job)
        return None if builds is None else builds[:limit]

    async def get_build(self, job: str, number: int) -> JenkinsBuild | None:
        self._check()
        return next((b for b in self.jobs.get(job, []) if b.number == number), None)

    async def get_console_text(self, job: str, number: int) -> str | None:
        self._check()
        return self.logs.get((job, number))

    async def job_exists(self, job: str) -> bool:
        self._check()
        return job in self.jobs

    async def get_job_description(self, job: str) -> str | None:
        self._check()
        if job not in self.jobs:
            return None
        # Jobs a test adds by hand (not through create_job) have no description.
        match = re.search(r"<description>(.*?)</description>", self.created_configs.get(job, ""))
        return match.group(1) if match else ""

    async def create_job(self, job: str, config_xml: str) -> bool:
        self._check()
        self.create_calls.append(job)
        if job.rpartition("/")[0] not in self.folders:
            return False
        if job not in self.jobs:
            self.jobs[job] = []
            self.created_configs[job] = config_xml
        return True

    async def update_job_config(self, job: str, config_xml: str) -> None:
        self._check()
        assert job in self.jobs, f"update of missing job {job}"
        self.created_configs[job] = config_xml
        self.config_updates.append(job)

    async def rename_job(self, job: str, new_name: str) -> None:
        self._check()
        new_job = f"{job.rpartition('/')[0]}/{new_name}"
        assert job in self.jobs and new_job not in self.jobs
        self.jobs[new_job] = self.jobs.pop(job)
        if job in self.created_configs:
            self.created_configs[new_job] = self.created_configs.pop(job)
        for (log_job, number) in list(self.logs):
            if log_job == job:
                self.logs[(new_job, number)] = self.logs.pop((log_job, number))
        self.renames.append((job, new_name))

    async def delete_job(self, job: str) -> None:
        self._check()
        self.jobs.pop(job, None)
        self.deleted_jobs.append(job)

    async def put_credentials(
        self,
        credential_id: str,
        *,
        username: str,
        password: str,
        description: str,
    ) -> None:
        self._check()
        self.credentials[credential_id] = (username, password)

    def _check(self) -> None:
        if self.unavailable:
            raise JenkinsError("Could not reach Jenkins")


class FakeJteTemplateSource:
    """Serves a fixed template, or fails like an unreachable URL."""

    def __init__(self, template: str | None) -> None:
        self.template = template

    async def get_template(self) -> str:
        from app.integrations.jte import JteTemplateError

        if self.template is None:
            raise JteTemplateError("Could not reach the pipeline template")
        return self.template
