import asyncio

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.models.message import Message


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
) -> tuple[dict[str, str], int]:
    password = "correct-horse-battery-staple"
    registration = request(
        application,
        "POST",
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Message Test User",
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
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    return headers, registration.json()["id"]


def create_group(
    application: FastAPI,
    headers: dict[str, str],
    name: str = "Message Test Group",
) -> int:
    response = request(
        application,
        "POST",
        "/api/v1/groups",
        headers=headers,
        json={"name": name},
    )
    assert response.status_code == 201
    return response.json()["id"]


def send_message(
    application: FastAPI,
    headers: dict[str, str],
    group_id: int,
    content: str,
) -> Response:
    return request(
        application,
        "POST",
        f"/api/v1/groups/{group_id}/messages",
        headers=headers,
        json={"content": content},
    )


def test_member_can_create_and_read_a_message(
    application: FastAPI,
    db_session: Session,
) -> None:
    headers, user_id = register_and_authenticate(
        application,
        "message-owner@example.com",
    )
    group_id = create_group(application, headers)

    created = send_message(application, headers, group_id, "  Hello group!  ")

    assert created.status_code == 201
    body = created.json()
    assert body["content"] == "Hello group!"
    assert body["group_id"] == group_id
    assert body["sender_id"] == user_id
    assert body["message_type"] == "user"

    stored = db_session.get(Message, body["id"])
    assert stored is not None
    assert stored.content == "Hello group!"

    history = request(
        application,
        "GET",
        f"/api/v1/groups/{group_id}/messages",
        headers=headers,
    )
    assert history.status_code == 200
    assert history.json()["items"] == [body]
    assert history.json()["has_more"] is False


def test_message_routes_require_authentication_and_membership(
    application: FastAPI,
) -> None:
    owner_headers, _ = register_and_authenticate(
        application,
        "message-acl-owner@example.com",
    )
    outsider_headers, _ = register_and_authenticate(
        application,
        "message-acl-outsider@example.com",
    )
    group_id = create_group(application, owner_headers)
    path = f"/api/v1/groups/{group_id}/messages"

    assert request(application, "GET", path).status_code == 401
    assert request(
        application,
        "POST",
        path,
        json={"content": "Not authenticated"},
    ).status_code == 401
    assert request(
        application,
        "GET",
        path,
        headers=outsider_headers,
    ).status_code == 403
    assert send_message(
        application,
        outsider_headers,
        group_id,
        "Not a member",
    ).status_code == 403

    missing_path = "/api/v1/groups/999999999/messages"
    assert request(
        application,
        "GET",
        missing_path,
        headers=outsider_headers,
    ).status_code == 404


def test_joined_member_can_send_messages(application: FastAPI) -> None:
    owner_headers, _ = register_and_authenticate(
        application,
        "joined-owner@example.com",
    )
    member_headers, member_id = register_and_authenticate(
        application,
        "joined-member@example.com",
    )
    group_id = create_group(application, owner_headers)
    join_response = request(
        application,
        "POST",
        f"/api/v1/groups/{group_id}/join",
        headers=member_headers,
    )

    created = send_message(
        application,
        member_headers,
        group_id,
        "A member message",
    )

    assert join_response.status_code == 200
    assert created.status_code == 201
    assert created.json()["sender_id"] == member_id


def test_message_content_validation(application: FastAPI) -> None:
    headers, _ = register_and_authenticate(
        application,
        "message-validation@example.com",
    )
    group_id = create_group(application, headers)

    blank = send_message(application, headers, group_id, "   \n\t")
    too_long = send_message(application, headers, group_id, "x" * 4001)

    assert blank.status_code == 422
    assert too_long.status_code == 422


def test_message_cursor_pagination_is_chronological(
    application: FastAPI,
) -> None:
    headers, _ = register_and_authenticate(
        application,
        "message-pagination@example.com",
    )
    group_id = create_group(application, headers)
    created = [
        send_message(application, headers, group_id, f"Message {number}").json()
        for number in range(1, 6)
    ]
    path = f"/api/v1/groups/{group_id}/messages"

    latest = request(application, "GET", f"{path}?limit=2", headers=headers)
    older = request(
        application,
        "GET",
        f"{path}?before_id={created[3]['id']}&limit=2",
        headers=headers,
    )
    newer = request(
        application,
        "GET",
        f"{path}?after_id={created[1]['id']}&limit=2",
        headers=headers,
    )

    assert [item["id"] for item in latest.json()["items"]] == [
        created[3]["id"],
        created[4]["id"],
    ]
    assert latest.json()["has_more"] is True
    assert [item["id"] for item in older.json()["items"]] == [
        created[1]["id"],
        created[2]["id"],
    ]
    assert older.json()["has_more"] is True
    assert [item["id"] for item in newer.json()["items"]] == [
        created[2]["id"],
        created[3]["id"],
    ]
    assert newer.json()["has_more"] is True


def test_message_pagination_rejects_conflicting_or_invalid_cursors(
    application: FastAPI,
) -> None:
    headers, _ = register_and_authenticate(
        application,
        "message-cursors@example.com",
    )
    group_id = create_group(application, headers)
    path = f"/api/v1/groups/{group_id}/messages"

    conflicting = request(
        application,
        "GET",
        f"{path}?before_id=10&after_id=20",
        headers=headers,
    )
    excessive_limit = request(
        application,
        "GET",
        f"{path}?limit=101",
        headers=headers,
    )

    assert conflicting.status_code == 422
    assert excessive_limit.status_code == 422


def test_database_rejects_an_unknown_message_type(
    application: FastAPI,
    db_session: Session,
) -> None:
    headers, user_id = register_and_authenticate(
        application,
        "message-constraint@example.com",
    )
    group_id = create_group(application, headers)
    db_session.add(
        Message(
            group_id=group_id,
            sender_id=user_id,
            content="Invalid message type",
            message_type="announcement",
        )
    )

    with pytest.raises(IntegrityError) as error:
        db_session.flush()

    constraint_name = getattr(
        getattr(error.value.orig, "diag", None),
        "constraint_name",
        None,
    )
    assert constraint_name == "ck_messages_valid_type"
