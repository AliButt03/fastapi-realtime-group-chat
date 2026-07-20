import asyncio

from httpx import ASGITransport, AsyncClient

from backend.app.core.config import Settings


def test_health_check_reports_runtime_environment(monkeypatch) -> None:
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://user:password@db:5432/test_db",
    )
    monkeypatch.setenv("ENVIRONMENT", "testing")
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

    # Import after setting the process environment because the runtime app is
    # intentionally configured from `.env` rather than fallback credentials.
    from backend.app.main import create_app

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
    )
    application = create_app(settings)

    async def request_health_check():
        transport = ASGITransport(app=application)
        async with AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            return await client.get("/health")

    response = asyncio.run(request_health_check())

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "environment": "testing"}
