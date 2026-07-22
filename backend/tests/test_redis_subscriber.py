import asyncio
from datetime import UTC, datetime
from typing import Any, cast

from backend.app.schemas.message import MessageRead
from backend.app.schemas.notification import SummaryNotification
from backend.app.websocket.manager import ConnectionManager
from backend.app.websocket.redis_subscriber import process_summary_notification


class RecordingSocket:
    def __init__(self) -> None:
        self.events: list[dict[str, object]] = []

    async def send_json(self, event: dict[str, object]) -> None:
        self.events.append(event)


def test_subscriber_loads_committed_message_before_local_broadcast() -> None:
    group_id = 7
    message_id = 99
    committed = MessageRead(
        id=message_id,
        group_id=group_id,
        sender_id=None,
        content="Committed distributed summary",
        message_type="system",
        created_at=datetime(2026, 7, 22, 0, 5, tzinfo=UTC),
    )

    manager = ConnectionManager()
    socket = RecordingSocket()
    manager.join(group_id, cast(Any, socket))
    loaded_notifications: list[SummaryNotification] = []

    def load_from_database(
        *,
        notification: SummaryNotification,
        session_factory: object,
    ) -> MessageRead:
        del session_factory
        loaded_notifications.append(notification)
        return committed

    processed = asyncio.run(
        process_summary_notification(
            f'{{"group_id":{group_id},"message_id":{message_id}}}',
            manager=manager,
            session_factory=cast(Any, lambda: None),
            message_loader=load_from_database,
        )
    )

    assert processed is True
    assert loaded_notifications == [
        SummaryNotification(group_id=group_id, message_id=message_id)
    ]
    assert socket.events[0]["type"] == "message.created"
    event_message = cast(dict[str, object], socket.events[0]["message"])
    assert event_message["id"] == message_id


def test_subscriber_rejects_invalid_notification_without_broadcast() -> None:
    manager = ConnectionManager()

    processed = asyncio.run(
        process_summary_notification(
            '{"group_id":1,"message_id":2,"content":"must not travel"}',
            manager=manager,
            session_factory=cast(Any, lambda: None),
        )
    )

    assert processed is False
