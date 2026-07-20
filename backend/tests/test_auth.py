import asyncio

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.security import verify_password
from backend.app.models.user import User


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


def register_user(application: FastAPI, email: str = "alice@example.com") -> Response:
    return request(
        application,
        "POST",
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "  Alice   Example  ",
            "password": "correct-horse-battery-staple",
        },
    )


def test_registration_normalizes_and_hashes_user_data(
    application: FastAPI,
    db_session: Session,
) -> None:
    response = register_user(application, "ALICE@EXAMPLE.COM")

    assert response.status_code == 201
    assert response.json()["email"] == "alice@example.com"
    assert response.json()["full_name"] == "Alice Example"
    assert response.json()["provider"] == "local"
    assert "password_hash" not in response.json()

    user = db_session.scalar(select(User).where(User.email == "alice@example.com"))
    assert user is not None
    assert user.password_hash != "correct-horse-battery-staple"
    assert verify_password("correct-horse-battery-staple", user.password_hash)
    assert user.provider == "local"
    assert user.provider_sub is None


def test_duplicate_registration_returns_conflict(application: FastAPI) -> None:
    assert register_user(application).status_code == 201

    response = register_user(application, "ALICE@example.com")

    assert response.status_code == 409
    assert response.json()["detail"] == "An account with this email already exists"


def test_login_token_resolves_the_current_user(application: FastAPI) -> None:
    assert register_user(application).status_code == 201

    login_response = request(
        application,
        "POST",
        "/api/v1/auth/login",
        json={
            "email": "ALICE@example.com",
            "password": "correct-horse-battery-staple",
        },
    )

    assert login_response.status_code == 200
    token = login_response.json()["access_token"]
    assert login_response.json()["token_type"] == "bearer"

    me_response = request(
        application,
        "GET",
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert me_response.status_code == 200
    assert me_response.json()["email"] == "alice@example.com"
    assert me_response.json()["provider"] == "local"


def test_login_rejects_invalid_credentials(application: FastAPI) -> None:
    assert register_user(application).status_code == 201

    response = request(
        application,
        "POST",
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "wrong-password"},
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_current_user_rejects_missing_and_invalid_tokens(
    application: FastAPI,
) -> None:
    missing_response = request(application, "GET", "/api/v1/auth/me")
    invalid_response = request(
        application,
        "GET",
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert missing_response.status_code == 401
    assert invalid_response.status_code == 401


def test_inactive_user_cannot_login_or_reuse_a_token(
    application: FastAPI,
    db_session: Session,
) -> None:
    assert register_user(application).status_code == 201
    login_response = request(
        application,
        "POST",
        "/api/v1/auth/login",
        json={
            "email": "alice@example.com",
            "password": "correct-horse-battery-staple",
        },
    )
    token = login_response.json()["access_token"]

    user = db_session.scalar(select(User).where(User.email == "alice@example.com"))
    assert user is not None
    user.is_active = False
    db_session.commit()

    login_again = request(
        application,
        "POST",
        "/api/v1/auth/login",
        json={
            "email": "alice@example.com",
            "password": "correct-horse-battery-staple",
        },
    )
    me_response = request(
        application,
        "GET",
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert login_again.status_code == 403
    assert me_response.status_code == 401
