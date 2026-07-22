from functools import lru_cache
from typing import Literal

from pydantic import AnyHttpUrl, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated configuration loaded from environment variables or local `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "FastAPI Group Chat"
    api_v1_prefix: str = "/api/v1"
    environment: Literal["development", "testing", "production"]
    database_url: str

    jwt_secret_key: str = Field(min_length=32)
    jwt_algorithm: Literal["HS256"]
    jwt_access_token_expire_minutes: int = Field(gt=0)
    jwt_issuer: str = Field(min_length=1)
    jwt_audience: str = Field(min_length=1)

    google_client_id: str = Field(min_length=1)
    google_client_secret: str = Field(min_length=1)
    google_redirect_uri: str = Field(min_length=1)
    oidc_session_secret_key: str = Field(min_length=32)
    frontend_base_url: AnyHttpUrl
    cors_origins: list[AnyHttpUrl] = Field(min_length=1)

    celery_broker_url: str = Field(min_length=1)
    celery_result_backend: str = Field(min_length=1)
    celery_result_expires_seconds: int = Field(gt=0)
    redis_notification_channel: str = Field(min_length=1)
    gemini_api_key: str = Field(min_length=1)
    gemini_model: str = Field(min_length=1)
    summary_schedule_hour_utc: int = Field(ge=0, le=23)
    summary_schedule_minute_utc: int = Field(ge=0, le=59)
    summary_max_messages: int = Field(gt=0, le=10_000)
    summary_max_prompt_characters: int = Field(ge=1_000, le=1_000_000)
    scheduler_worker_concurrency: int = Field(gt=0)
    summary_worker_concurrency: int = Field(gt=0)
    ai_worker_concurrency: int = Field(gt=0)
    notification_worker_concurrency: int = Field(gt=0)

    @model_validator(mode="after")
    def reject_example_secret_in_production(self) -> "Settings":
        if (
            self.environment == "production"
            and self.jwt_secret_key
            == "replace-with-a-long-random-secret-at-least-32-characters"
        ):
            raise ValueError("Production must use a unique JWT secret")
        if self.oidc_session_secret_key == self.jwt_secret_key:
            raise ValueError("JWT and OIDC session secrets must be different")
        return self


@lru_cache
def get_settings() -> Settings:
    """Load and cache the application's validated environment configuration."""

    # Required values come from BaseSettings sources at runtime. Pylance sees
    # only the model fields and cannot infer that `.env` supplies them here.
    return Settings()  # pyright: ignore[reportCallIssue]
