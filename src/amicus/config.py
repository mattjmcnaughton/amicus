"""Application configuration via environment variables."""

from typing import Literal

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

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
