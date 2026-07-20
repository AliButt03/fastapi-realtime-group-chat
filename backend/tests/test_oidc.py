import asyncio
from collections.abc import Mapping
from urllib.parse import parse_qs, urlparse

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.requests import Request
from starlette.responses import RedirectResponse

from backend.app.api.routes.oidc import get_google_oidc_client
from backend.app.core.oidc import OIDCClaimsError
from backend.app.models.user import User


class FakeGoogleOIDCClient:
    def __init__(
        self,
        claims: Mapping[str, object] | None = None,
        *,
        fail: bool = False,
    ) -> None:
        self.claims = claims or {}
        self.fail = fail

    async def authorize_redirect(self, request: Request) -> RedirectResponse:
        return RedirectResponse("https://accounts.google.test/authorize")

    async def fetch_verified_claims(
        self,
        request: Request,
    ) -> Mapping[str, object]:
        if self.fail:
            raise OIDCClaimsError("mock verification failure")
        return self.claims


def request(
    application: FastAPI,
    method: str,
    path: str,
    **kwargs,
) -> Response:
    async def send() -> Response:
        transport = ASGITransport(app=application)
        async with AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(send())


def google_claims(
    *,
    email: str = "google-user@example.com",
    provider_sub: str = "google-sub-123",
    email_verified: bool = True,
) -> dict[str, object]:
    return {
        "sub": provider_sub,
        "email": email,
        "email_verified": email_verified,
        "name": "Google User",
    }


def override_google_client(
    application: FastAPI,
    client: FakeGoogleOIDCClient,
) -> None:
    application.dependency_overrides[get_google_oidc_client] = lambda: client


def test_google_login_starts_authorization_redirect(application: FastAPI) -> None:
    override_google_client(application, FakeGoogleOIDCClient())

    response = request(
        application,
        "GET",
        "/api/v1/auth/google/login",
        follow_redirects=False,
    )

    assert response.status_code == 307
    assert response.headers["location"] == "https://accounts.google.test/authorize"


def test_google_callback_creates_user_and_issues_application_token(
    application: FastAPI,
    db_session: Session,
) -> None:
    override_google_client(
        application,
        FakeGoogleOIDCClient(google_claims()),
    )

    callback_response = request(
        application,
        "GET",
        "/api/v1/auth/google/callback",
    )

    assert callback_response.status_code == 302
    location = callback_response.headers["location"]
    assert location.startswith("http://testfrontend/#access_token=")
    token = parse_qs(urlparse(location).fragment)["access_token"][0]
    me_response = request(
        application,
        "GET",
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_response.status_code == 200
    assert me_response.json()["email"] == "google-user@example.com"
    assert me_response.json()["provider"] == "google"

    user = db_session.scalar(
        select(User).where(User.email == "google-user@example.com")
    )
    assert user is not None
    assert user.password_hash is None
    assert user.provider == "google"
    assert user.provider_sub == "google-sub-123"


def test_google_identity_is_reused_without_duplicate_user(
    application: FastAPI,
    db_session: Session,
) -> None:
    override_google_client(
        application,
        FakeGoogleOIDCClient(google_claims()),
    )

    first_response = request(
        application,
        "GET",
        "/api/v1/auth/google/callback",
    )
    second_response = request(
        application,
        "GET",
        "/api/v1/auth/google/callback",
    )

    assert first_response.status_code == 302
    assert second_response.status_code == 302
    user_count = db_session.scalar(
        select(func.count())
        .select_from(User)
        .where(
            User.provider == "google",
            User.provider_sub == "google-sub-123",
        )
    )
    assert user_count == 1


def test_google_login_does_not_silently_link_local_email(
    application: FastAPI,
) -> None:
    registration = request(
        application,
        "POST",
        "/api/v1/auth/register",
        json={
            "email": "shared@example.com",
            "full_name": "Local User",
            "password": "correct-horse-battery-staple",
        },
    )
    assert registration.status_code == 201
    override_google_client(
        application,
        FakeGoogleOIDCClient(google_claims(email="shared@example.com")),
    )

    response = request(
        application,
        "GET",
        "/api/v1/auth/google/callback",
    )

    assert response.status_code == 409


def test_google_callback_rejects_unverified_or_invalid_claims(
    application: FastAPI,
) -> None:
    override_google_client(
        application,
        FakeGoogleOIDCClient(google_claims(email_verified=False)),
    )
    unverified_response = request(
        application,
        "GET",
        "/api/v1/auth/google/callback",
    )

    override_google_client(application, FakeGoogleOIDCClient(fail=True))
    invalid_response = request(
        application,
        "GET",
        "/api/v1/auth/google/callback",
    )

    assert unverified_response.status_code == 401
    assert invalid_response.status_code == 401
