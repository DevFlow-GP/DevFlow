from functools import lru_cache
from typing import Literal

from cryptography.fernet import Fernet
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str
    # HS256 needs a key of at least 32 bytes (RFC 7518 §3.2).
    jwt_secret: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    # The Vite dev server's default address.
    cors_allowed_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    # Where emailed links and the GitHub OAuth redirect send the browser.
    frontend_url: str = "http://localhost:5173"

    # GitHub OAuth App. Optional: without them the /github endpoints return 503.
    github_client_id: str | None = None
    github_client_secret: str | None = None
    github_redirect_uri: str = "http://localhost:8000/github/callback"
    github_token_encryption_key: str | None = None

    # Builds on push. The public URL GitHub calls, ending in /webhooks/github
    # (GitHub can't reach localhost; use a tunnel in development), and the secret
    # it signs those calls with. Optional: without them builds are started by hand.
    github_webhook_url: str | None = None
    github_webhook_secret: str | None = Field(default=None, min_length=32)

    # Jenkins, with an API token (Jenkins > your user > Security > API Token).
    # Optional: without them the build endpoints return 503.
    jenkins_url: str | None = None
    jenkins_user: str | None = None
    jenkins_token: str | None = None

    # Shared with Jenkins, which uses it to report deploys (POST /internal/deployments).
    # Optional: without it those reports are refused, and apps show as not deployed.
    devflow_api_token: str | None = Field(default=None, min_length=32)

    # The JTE template user-app builds run (pipeline_templates/user_apps/Jenkinsfile),
    # read for the stages the New Project form shows. Optional: without it the
    # form says the stages couldn't be loaded.
    jte_template_url: str | None = None
    # Apps will be served at <app name>.<apps_domain>. Optional until deploys exist.
    apps_domain: str | None = None

    # Emails (verification, password reset). "console" logs them instead of
    # sending, for local development; "smtp" sends through the server below.
    email_backend: Literal["console", "smtp"] = "console"
    email_from: str = "DevFlow <no-reply@devflow.local>"
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    # STARTTLS on port 587 (most providers); set false only for a local test server.
    smtp_starttls: bool = True

    email_verification_expire_hours: int = 24
    password_reset_expire_minutes: int = 30

    # Off only for load tests; the limits themselves live in app/core/rate_limit.py.
    rate_limit_enabled: bool = True

    @field_validator(
        "github_client_id",
        "github_client_secret",
        "github_token_encryption_key",
        "github_webhook_url",
        "github_webhook_secret",
        "jenkins_url",
        "jenkins_user",
        "jenkins_token",
        "devflow_api_token",
        "jte_template_url",
        "apps_domain",
        "smtp_host",
        "smtp_username",
        "smtp_password",
        mode="before",
    )
    @classmethod
    def empty_to_none(cls, value: object) -> object:
        return value or None

    @field_validator("github_token_encryption_key")
    @classmethod
    def must_be_fernet_key(cls, value: str | None) -> str | None:
        if value is not None:
            Fernet(value.encode())  # raises ValueError for a malformed key
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
