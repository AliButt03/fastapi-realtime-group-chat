import asyncio
from typing import Any, cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketDisconnect

from backend.app.models.message import Message
from backend.app.websocket.manager import ConnectionManager


def register_and_authenticate(
    client: TestClient,
    email: str,
) -> tuple[str, int]:
    password = "correct-horse-battery-staple"
    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "WebSocket Test User",
            "password": password,
        },
    )
    assert registration.status_code == 201

    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    return login.json()["access_token"], registration.json()["id"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def create_group(client: TestClient, token: str, name: str) -> int:
    response = client.post(
        "/api/v1/groups",
        headers=bearer(token),
        json={"name": name},
    )
    assert response.status_code == 201
    return response.json()["id"]


def authenticate_socket(socket: Any, token: str) -> dict[str, object]:
    socket.send_json({"type": "auth.authenticate", "token": token})
    return cast(dict[str, object], socket.receive_json())


def test_member_authenticates_and_persists_before_broadcast(
    application: FastAPI,
    db_session: Session,
) -> None:
    with TestClient(application) as client:
        token, user_id = register_and_authenticate(
            client,
            "websocket-member@example.com",
        )
        group_id = create_group(client, token, "Realtime Group")
        manager: ConnectionManager = application.state.websocket_manager

        with client.websocket_connect(f"/api/v1/ws/groups/{group_id}") as socket:
            assert authenticate_socket(socket, token) == {
                "type": "connection.accepted",
                "group_id": group_id,
            }
            assert manager.connection_count(group_id) == 1

            socket.send_json({"type": "message.send", "content": "  Live hello  "})
            event = socket.receive_json()

            assert event["type"] == "message.created"
            assert event["message"]["content"] == "Live hello"
            assert event["message"]["sender_id"] == user_id
            stored = db_session.get(Message, event["message"]["id"])
            assert stored is not None
            assert stored.content == "Live hello"

        assert manager.connection_count(group_id) == 0


def test_two_members_receive_same_group_broadcast(application: FastAPI) -> None:
    with TestClient(application) as client:
        owner_token, _ = register_and_authenticate(
            client,
            "websocket-owner@example.com",
        )
        member_token, _ = register_and_authenticate(
            client,
            "websocket-second-member@example.com",
        )
        group_id = create_group(client, owner_token, "Broadcast Group")
        join = client.post(
            f"/api/v1/groups/{group_id}/join",
            headers=bearer(member_token),
        )
        assert join.status_code == 200

        path = f"/api/v1/ws/groups/{group_id}"
        with (
            client.websocket_connect(path) as owner_socket,
            client.websocket_connect(path) as member_socket,
        ):
            assert authenticate_socket(owner_socket, owner_token)["type"] == (
                "connection.accepted"
            )
            assert authenticate_socket(member_socket, member_token)["type"] == (
                "connection.accepted"
            )

            owner_socket.send_json(
                {"type": "message.send", "content": "Everyone receives this"}
            )
            owner_event = owner_socket.receive_json()
            member_event = member_socket.receive_json()

            assert owner_event == member_event
            assert owner_event["type"] == "message.created"


def test_typing_events_use_authenticated_identity_and_clear_on_disconnect(
    application: FastAPI,
) -> None:
    with TestClient(application) as client:
        owner_token, owner_id = register_and_authenticate(
            client,
            "typing-owner@example.com",
        )
        member_token, _ = register_and_authenticate(
            client,
            "typing-member@example.com",
        )
        group_id = create_group(client, owner_token, "Typing Group")
        assert client.post(
            f"/api/v1/groups/{group_id}/join",
            headers=bearer(member_token),
        ).status_code == 200

        path = f"/api/v1/ws/groups/{group_id}"
        with client.websocket_connect(path) as member_socket:
            authenticate_socket(member_socket, member_token)
            with client.websocket_connect(path) as owner_socket:
                authenticate_socket(owner_socket, owner_token)
                owner_socket.send_json({"type": "typing.start"})
                assert member_socket.receive_json() == {
                    "type": "typing.changed",
                    "group_id": group_id,
                    "user_id": owner_id,
                    "full_name": "WebSocket Test User",
                    "is_typing": True,
                }

            # Leaving the socket while typing broadcasts cleanup so another
            # member does not retain a permanently stale indicator.
            assert member_socket.receive_json() == {
                "type": "typing.changed",
                "group_id": group_id,
                "user_id": owner_id,
                "full_name": "WebSocket Test User",
                "is_typing": False,
            }


def test_sending_message_clears_typing_before_message_broadcast(
    application: FastAPI,
) -> None:
    with TestClient(application) as client:
        owner_token, _ = register_and_authenticate(
            client,
            "typing-send-owner@example.com",
        )
        member_token, _ = register_and_authenticate(
            client,
            "typing-send-member@example.com",
        )
        group_id = create_group(client, owner_token, "Typing Send Group")
        assert client.post(
            f"/api/v1/groups/{group_id}/join",
            headers=bearer(member_token),
        ).status_code == 200

        path = f"/api/v1/ws/groups/{group_id}"
        with (
            client.websocket_connect(path) as owner_socket,
            client.websocket_connect(path) as member_socket,
        ):
            authenticate_socket(owner_socket, owner_token)
            authenticate_socket(member_socket, member_token)
            owner_socket.send_json({"type": "typing.start"})
            assert member_socket.receive_json()["is_typing"] is True

            owner_socket.send_json({"type": "message.send", "content": "Done"})
            assert member_socket.receive_json()["is_typing"] is False
            assert member_socket.receive_json()["type"] == "message.created"
            assert owner_socket.receive_json()["type"] == "message.created"


@pytest.mark.parametrize(
    ("token_kind", "expected_code"),
    [
        ("invalid", "invalid_credentials"),
        ("non_member", "membership_required"),
        ("missing_group", "group_not_found"),
    ],
)
def test_authentication_and_membership_rejections(
    application: FastAPI,
    token_kind: str,
    expected_code: str,
) -> None:
    with TestClient(application) as client:
        owner_token, _ = register_and_authenticate(
            client,
            f"websocket-rejection-owner-{token_kind}@example.com",
        )
        outsider_token, _ = register_and_authenticate(
            client,
            f"websocket-rejection-outsider-{token_kind}@example.com",
        )
        group_id = create_group(client, owner_token, f"Rejected {token_kind}")
        if token_kind == "invalid":
            token = "not-a-valid-jwt"
        elif token_kind == "missing_group":
            token = owner_token
            group_id = 9_999_999_999
        else:
            token = outsider_token

        with client.websocket_connect(f"/api/v1/ws/groups/{group_id}") as socket:
            socket.send_json({"type": "auth.authenticate", "token": token})
            error = socket.receive_json()
            assert error["type"] == "chat.error"
            assert error["code"] == expected_code
            with pytest.raises(WebSocketDisconnect) as disconnected:
                socket.receive_json()
            assert disconnected.value.code == 1008


def test_first_event_must_authenticate(application: FastAPI) -> None:
    with TestClient(application) as client:
        token, _ = register_and_authenticate(
            client,
            "websocket-first-event@example.com",
        )
        group_id = create_group(client, token, "First Event Group")

        with client.websocket_connect(f"/api/v1/ws/groups/{group_id}") as socket:
            socket.send_json({"type": "message.send", "content": "Too early"})
            error = socket.receive_json()
            assert error["code"] == "invalid_authentication_event"
            with pytest.raises(WebSocketDisconnect):
                socket.receive_json()


def test_invalid_message_does_not_end_authenticated_connection(
    application: FastAPI,
) -> None:
    with TestClient(application) as client:
        token, _ = register_and_authenticate(
            client,
            "websocket-validation@example.com",
        )
        group_id = create_group(client, token, "Validation Group")

        with client.websocket_connect(f"/api/v1/ws/groups/{group_id}") as socket:
            authenticate_socket(socket, token)
            socket.send_json({"type": "message.send", "content": "   "})
            assert socket.receive_json()["code"] == "invalid_message"

            socket.send_json({"type": "message.send", "content": "Valid now"})
            assert socket.receive_json()["type"] == "message.created"


def test_connection_manager_isolates_group_rooms() -> None:
    class RecordingSocket:
        def __init__(self) -> None:
            self.events: list[dict[str, object]] = []

        async def send_json(self, event: dict[str, object]) -> None:
            self.events.append(event)

    manager = ConnectionManager()
    first = RecordingSocket()
    second = RecordingSocket()
    manager.join(1, cast(Any, first))
    manager.join(2, cast(Any, second))

    asyncio.run(manager.broadcast(1, {"type": "message.created"}))

    assert first.events == [{"type": "message.created"}]
    assert second.events == []


def test_connection_manager_can_exclude_typing_sender() -> None:
    class RecordingSocket:
        def __init__(self) -> None:
            self.events: list[dict[str, object]] = []

        async def send_json(self, event: dict[str, object]) -> None:
            self.events.append(event)

    manager = ConnectionManager()
    sender = RecordingSocket()
    receiver = RecordingSocket()
    manager.join(7, cast(Any, sender))
    manager.join(7, cast(Any, receiver))

    asyncio.run(
        manager.broadcast(
            7,
            {"type": "typing.changed"},
            exclude=cast(Any, sender),
        )
    )

    assert sender.events == []
    assert receiver.events == [{"type": "typing.changed"}]
