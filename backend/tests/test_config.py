from backend.app.core.config import Settings


def test_settings_accept_explicit_test_configuration() -> None:
    settings = Settings(
        _env_file=None,
        environment="testing",
        database_url="postgresql+psycopg://user:password@db:5432/test_db",
        jwt_secret_key="test-secret-that-is-at-least-32-characters",
        jwt_algorithm="HS256",
        jwt_access_token_expire_minutes=30,
        jwt_issuer="test-chat-app",
        jwt_audience="test-chat-users",
        google_client_id="test-google-client-id",
        google_client_secret="test-google-client-secret",
        google_redirect_uri="http://testserver/api/v1/auth/google/callback",
        oidc_session_secret_key=(
            "different-test-oidc-secret-at-least-32-characters"
        ),
        frontend_base_url="http://testfrontend",
        cors_origins=["http://testfrontend"],
        celery_broker_url="redis://localhost:6379/15",
        celery_result_backend="redis://localhost:6379/14",
        celery_result_expires_seconds=86400,
        redis_notification_channel="test:system-messages",
        gemini_api_key="test-gemini-api-key",
        gemini_model="test-gemini-model",
        summary_schedule_hour_utc=0,
        summary_schedule_minute_utc=5,
        summary_max_messages=1000,
        summary_max_prompt_characters=100000,
        scheduler_worker_concurrency=1,
        summary_worker_concurrency=1,
        ai_worker_concurrency=1,
        notification_worker_concurrency=1,
    )

    assert settings.environment == "testing"
    assert settings.database_url.endswith("/test_db")


def test_settings_read_the_runtime_environment(monkeypatch) -> None:
    database_url = "postgresql+psycopg://user:password@db:5432/chat_app"
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv(
        "JWT_SECRET_KEY",
        "test-secret-that-is-at-least-32-characters",
    )
    monkeypatch.setenv("JWT_ALGORITHM", "HS256")
    monkeypatch.setenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "30")
    monkeypatch.setenv("JWT_ISSUER", "test-chat-app")
    monkeypatch.setenv("JWT_AUDIENCE", "test-chat-users")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-google-client-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-google-client-secret")
    monkeypatch.setenv(
        "GOOGLE_REDIRECT_URI",
        "http://testserver/api/v1/auth/google/callback",
    )
    monkeypatch.setenv(
        "OIDC_SESSION_SECRET_KEY",
        "different-test-oidc-secret-at-least-32-characters",
    )
    monkeypatch.setenv("FRONTEND_BASE_URL", "http://testfrontend")
    monkeypatch.setenv("CORS_ORIGINS", '["http://testfrontend"]')
    monkeypatch.setenv("CELERY_BROKER_URL", "redis://localhost:6379/15")
    monkeypatch.setenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/14")
    monkeypatch.setenv("CELERY_RESULT_EXPIRES_SECONDS", "86400")
    monkeypatch.setenv("REDIS_NOTIFICATION_CHANNEL", "test:system-messages")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-api-key")
    monkeypatch.setenv("GEMINI_MODEL", "test-gemini-model")
    monkeypatch.setenv("SUMMARY_SCHEDULE_HOUR_UTC", "0")
    monkeypatch.setenv("SUMMARY_SCHEDULE_MINUTE_UTC", "5")
    monkeypatch.setenv("SUMMARY_MAX_MESSAGES", "1000")
    monkeypatch.setenv("SUMMARY_MAX_PROMPT_CHARACTERS", "100000")
    monkeypatch.setenv("SCHEDULER_WORKER_CONCURRENCY", "1")
    monkeypatch.setenv("SUMMARY_WORKER_CONCURRENCY", "1")
    monkeypatch.setenv("AI_WORKER_CONCURRENCY", "1")
    monkeypatch.setenv("NOTIFICATION_WORKER_CONCURRENCY", "1")

    settings = Settings(_env_file=None)

    assert settings.database_url == database_url
    assert settings.environment == "development"
    assert str(settings.frontend_base_url).rstrip("/") == "http://testfrontend"
    assert settings.gemini_model == "test-gemini-model"
