"""Application configuration via environment variables."""

from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    log_level: str = "INFO"
    log_format: str = "json"
    host: str = "0.0.0.0"
    port: int = 8000

    database_url: str = "postgresql+asyncpg://localhost:5432/amicus"

    # Production unless set otherwise, so dev-only shortcuts stay off by default.
    environment: Literal["development", "test", "production"] = "production"
    # In development without sign-in, every request acts as this synthetic
    # User; the app refuses to start with it outside development.
    dev_user_email: str = ""

    # Sign-in: OIDC (Auth0) code flow with PKCE. Only a verified email on the
    # allowlist gets a session. BROWSER_ORIGIN is the app's public origin.
    browser_origin: str = ""
    browser_csrf_secret: SecretStr = SecretStr("")
    oidc_issuer: str = ""
    oidc_client_id: str = ""
    oidc_client_secret: SecretStr = SecretStr("")
    oidc_allowed_emails: list[str] = []
    # Admins (the owner) also see Report bug. Checked on every request, so
    # removing an email takes effect at once; it never grants sign-in.
    admin_emails: list[str] = []
    session_hours: int = 24 * 30
    # New emails the landing page's Request access form accepts per hour, across
    # everyone; past it the form answers 429.
    access_requests_per_hour: int = 30

    # "stub" is the deterministic test model: nothing leaves Amicus. Anything
    # else is an OpenRouter model id, called on the User's own key and routed
    # only to zero-data-retention endpoints.
    model: str = "stub"
    # The stronger model a person can switch on in chat ("Think harder") for one
    # question or the rest of a conversation, with the same key and routing.
    think_harder_model: str = "anthropic/claude-sonnet-5.6"
    openrouter_api_url: str = "https://openrouter.ai/api/v1"
    # Tests set this to false so no request reaches a model provider by accident.
    allow_model_requests: bool = True
    # Fernet keys that encrypt each User's OpenRouter key at rest, comma
    # separated: the first encrypts, and any of them decrypts during rotation.
    key_encryption_key: SecretStr = SecretStr("")

    # Encrypts uploaded files and sensitive text (services/crypto.py): 32 random
    # bytes in URL-safe base64, made on the owner's own computer, never in code.
    document_master_key: SecretStr = SecretStr("")
    document_master_key_version: int = Field(default=1, ge=1)
    # The key before the current one, while data sealed with it remains.
    document_master_key_previous: SecretStr = SecretStr("")

    max_upload_bytes: int = 10 * 1024 * 1024

    # Web Push: the VAPID private key from `just vapid-keys`. Without it the
    # notifications config route answers 404 and nothing is sent.
    vapid_private_key: SecretStr = SecretStr("")
    # Local tests only: append payloads to this file instead of sending them.
    # Refused unless BROWSER_ORIGIN is a loopback origin.
    push_record_file: str = ""

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    @field_validator("database_url")
    @classmethod
    def _asyncpg_url(cls, url: str) -> str:
        """Accept a libpq URL such as Neon's as is and convert it for asyncpg.

        asyncpg rejects libpq's sslmode and channel_binding parameters, so
        sslmode becomes asyncpg's ssl and channel_binding is dropped (asyncpg
        still authenticates with SCRAM).
        """
        scheme, sep, rest = url.partition("://")
        if scheme in ("postgres", "postgresql"):
            scheme = "postgresql+asyncpg"
        base, _, query = rest.partition("?")
        params = []
        for pair in filter(None, query.split("&")):
            name, _, value = pair.partition("=")
            if name == "sslmode":
                params.append(f"ssl={value}")
            elif name != "channel_binding":
                params.append(pair)
        return f"{scheme}{sep}{base}" + (f"?{'&'.join(params)}" if params else "")

    @field_validator("oidc_allowed_emails", "admin_emails")
    @classmethod
    def _normalize_emails(cls, emails: list[str]) -> list[str]:
        return [email.strip().casefold() for email in emails if email.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    def email_allowed(self, email: object) -> bool:
        """Whether `email` is on the allowlist. Email case never matters."""
        return (
            isinstance(email, str)
            and email.strip().casefold() in self.oidc_allowed_emails
        )

    def is_admin(self, email: object) -> bool:
        """Whether `email` is an admin. Email case never matters."""
        return isinstance(email, str) and email.strip().casefold() in self.admin_emails


settings = Settings()
