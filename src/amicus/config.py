"""Application configuration via environment variables."""

from pathlib import Path
from typing import Literal

from pydantic import SecretStr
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
    # Real sign-in is deferred. In development every request acts as this
    # synthetic User; the app refuses to start with it outside development.
    dev_user_email: str = ""

    # "stub" is the deterministic test model: nothing leaves Amicus. Anything
    # else is an OpenRouter model id, called on the User's own key and routed
    # only to zero-data-retention endpoints.
    model: str = "stub"
    openrouter_api_url: str = "https://openrouter.ai/api/v1"
    # Tests set this to false so no request reaches a model provider by accident.
    allow_model_requests: bool = True
    # Fernet key that encrypts each User's OpenRouter key at rest.
    key_encryption_key: SecretStr = SecretStr("")

    # Uploaded files live outside the repository, under generated names.
    upload_dir: Path = Path.home() / ".local" / "share" / "amicus" / "uploads"
    max_upload_bytes: int = 10 * 1024 * 1024

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
