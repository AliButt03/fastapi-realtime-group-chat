import asyncio

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.models.group import Group
from backend.app.models.group_member import GroupMember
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


def register_and_authenticate(
    application: FastAPI,
    email: str,
) -> dict[str, str]:
    password = "correct-horse-battery-staple"
    registration = request(
        application,
        "POST",
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Group Test User",
            "password": password,
        },
    )
    assert registration.status_code == 201

    login = request(
        application,
        "POST",
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def create_group(
    application: FastAPI,
    headers: dict[str, str],
    name: str = "Backend Study Group",
) -> Response:
    return request(
        application,
        "POST",
        "/api/v1/groups",
        headers=headers,
        json={"name": name},
    )


def test_group_routes_require_authentication(application: FastAPI) -> None:
    create_response = request(
        application,
        "POST",
        "/api/v1/groups",
        json={"name": "Private Group"},
    )
    list_response = request(application, "GET", "/api/v1/groups")

    assert create_response.status_code == 401
    assert list_response.status_code == 401


def test_create_group_normalizes_name_and_adds_owner_atomically(
    application: FastAPI,
    db_session: Session,
) -> None:
    headers = register_and_authenticate(application, "owner@example.com")

    response = create_group(
        application,
        headers,
        "  Backend   Study   Group  ",
    )

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Backend Study Group"

    group = db_session.get(Group, body["id"])
    membership = db_session.get(
        GroupMember,
        (body["id"], body["created_by_id"]),
    )
    assert group is not None
    assert membership is not None
    assert membership.role == "owner"


def test_group_list_marks_membership_without_hiding_open_groups(
    application: FastAPI,
) -> None:
    alice_headers = register_and_authenticate(application, "alice-groups@example.com")
    bob_headers = register_and_authenticate(application, "bob-groups@example.com")
    alice_group = create_group(application, alice_headers, "Alice Group").json()
    bob_group = create_group(application, bob_headers, "Bob Group").json()

    response = request(
        application,
        "GET",
        "/api/v1/groups",
        headers=alice_headers,
    )

    assert response.status_code == 200
    groups_by_id = {group["id"]: group for group in response.json()}
    assert groups_by_id[alice_group["id"]]["is_member"] is True
    assert groups_by_id[bob_group["id"]]["is_member"] is False


def test_join_is_open_and_idempotent(
    application: FastAPI,
    db_session: Session,
) -> None:
    owner_headers = register_and_authenticate(application, "join-owner@example.com")
    member_headers = register_and_authenticate(application, "join-member@example.com")
    group_id = create_group(application, owner_headers).json()["id"]

    first_join = request(
        application,
        "POST",
        f"/api/v1/groups/{group_id}/join",
        headers=member_headers,
    )
    second_join = request(
        application,
        "POST",
        f"/api/v1/groups/{group_id}/join",
        headers=member_headers,
    )

    assert first_join.status_code == 200
    assert second_join.status_code == 200
    assert first_join.json() == second_join.json()
    assert first_join.json()["role"] == "member"

    membership_count = db_session.scalar(
        select(func.count())
        .select_from(GroupMember)
        .where(GroupMember.group_id == group_id)
    )
    assert membership_count == 2


def test_group_detail_enforces_existence_before_membership(
    application: FastAPI,
) -> None:
    owner_headers = register_and_authenticate(application, "acl-owner@example.com")
    outsider_headers = register_and_authenticate(
        application,
        "acl-outsider@example.com",
    )
    group_id = create_group(application, owner_headers).json()["id"]

    member_response = request(
        application,
        "GET",
        f"/api/v1/groups/{group_id}",
        headers=owner_headers,
    )
    outsider_response = request(
        application,
        "GET",
        f"/api/v1/groups/{group_id}",
        headers=outsider_headers,
    )
    missing_response = request(
        application,
        "GET",
        "/api/v1/groups/999999999",
        headers=outsider_headers,
    )

    assert member_response.status_code == 200
    assert outsider_response.status_code == 403
    assert missing_response.status_code == 404


def test_group_creation_validates_name_and_join_validates_group(
    application: FastAPI,
) -> None:
    headers = register_and_authenticate(application, "validation@example.com")

    blank_name = create_group(application, headers, "   ")
    missing_group = request(
        application,
        "POST",
        "/api/v1/groups/999999999/join",
        headers=headers,
    )

    assert blank_name.status_code == 422
    assert missing_group.status_code == 404


def test_database_rejects_an_unknown_membership_role(
    application: FastAPI,
    db_session: Session,
) -> None:
    owner_headers = register_and_authenticate(application, "role-owner@example.com")
    register_and_authenticate(application, "role-member@example.com")
    group_id = create_group(application, owner_headers).json()["id"]
    member = db_session.scalar(
        select(User).where(User.email == "role-member@example.com")
    )
    assert member is not None

    db_session.add(
        GroupMember(
            group_id=group_id,
            user_id=member.id,
            role="administrator",
        )
    )
    with pytest.raises(IntegrityError) as error:
        db_session.flush()

    constraint_name = getattr(
        getattr(error.value.orig, "diag", None),
        "constraint_name",
        None,
    )
    assert constraint_name == "ck_group_members_valid_role"
