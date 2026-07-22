import os
from collections.abc import Generator

import pytest
from fastapi import FastAPI
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings


os.environ.setdefault(
    "JWT_SECRET_KEY",
    "test-secret-that-is-at-least-32-characters",
)
os.environ.setdefault("JWT_ALGORITHM", "HS256")
os.environ.setdefault("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "30")
os.environ.setdefault("JWT_ISSUER", "test-chat-app")
os.environ.setdefault("JWT_AUDIENCE", "test-chat-users")
os.environ.setdefault("GOOGLE_CLIENT_ID", "test-google-client-id")
os.environ.setdefault("GOOGLE_CLIENT_SECRET", "test-google-client-secret")
os.environ.setdefault(
    "GOOGLE_REDIRECT_URI",
    "http://testserver/api/v1/auth/google/callback",
)
os.environ.setdefault(
    "OIDC_SESSION_SECRET_KEY",
    "different-test-oidc-secret-at-least-32-characters",
)
os.environ.setdefault("FRONTEND_BASE_URL", "http://testfrontend")
os.environ.setdefault("CORS_ORIGINS", '["http://testfrontend"]')
os.environ.setdefault("CELERY_BROKER_URL", "redis://localhost:6379/15")
os.environ.setdefault("CELERY_RESULT_BACKEND", "redis://localhost:6379/14")
os.environ.setdefault("CELERY_RESULT_EXPIRES_SECONDS", "86400")
os.environ.setdefault("REDIS_NOTIFICATION_CHANNEL", "test:system-messages")
os.environ.setdefault("GEMINI_API_KEY", "test-gemini-api-key")
os.environ.setdefault("GEMINI_MODEL", "test-gemini-model")
os.environ.setdefault("SUMMARY_SCHEDULE_HOUR_UTC", "0")
os.environ.setdefault("SUMMARY_SCHEDULE_MINUTE_UTC", "5")
os.environ.setdefault("SUMMARY_MAX_MESSAGES", "1000")
os.environ.setdefault("SUMMARY_MAX_PROMPT_CHARACTERS", "100000")
os.environ.setdefault("SCHEDULER_WORKER_CONCURRENCY", "1")
os.environ.setdefault("SUMMARY_WORKER_CONCURRENCY", "1")
os.environ.setdefault("AI_WORKER_CONCURRENCY", "1")
os.environ.setdefault("NOTIFICATION_WORKER_CONCURRENCY", "1")

# The test process supplies these required values through `.env` and the
# environment defaults above, which Pylance cannot infer statically.
runtime_settings = Settings()  # pyright: ignore[reportCallIssue]
test_database_url = runtime_settings.database_url.replace(
    "@postgres:",
    "@localhost:",
)
os.environ["DATABASE_URL"] = test_database_url
os.environ["ENVIRONMENT"] = "testing"
get_settings.cache_clear()

from backend.app.db.session import get_db, get_session_factory  # noqa: E402
from backend.app.main import create_app  # noqa: E402


test_engine = create_engine(test_database_url, pool_pre_ping=True)


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    connection = test_engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def application(db_session: Session) -> Generator[FastAPI, None, None]:
    settings = Settings(_env_file=None)
    app = create_app(settings)

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    def override_session_factory():  # type: ignore[no-untyped-def]
        def create_test_session() -> Session:
            return Session(
                bind=db_session.connection(),
                join_transaction_mode="create_savepoint",
                expire_on_commit=False,
            )

        return create_test_session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_session_factory] = override_session_factory
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        yield app
    finally:
        app.dependency_overrides.clear()
