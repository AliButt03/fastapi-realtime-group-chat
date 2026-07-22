import json

from backend.app.services.notification_service import NotificationService


class RecordingPublisher:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.closed = False

    def publish(self, channel: str, message: str) -> int:
        self.calls.append((channel, message))
        return 1

    def close(self) -> None:
        self.closed = True


def test_notification_contains_only_database_identifiers() -> None:
    publisher = RecordingPublisher()
    service = NotificationService(
        channel="test:system-messages",
        publisher=publisher,
    )

    service.publish_summary(group_id=7, message_id=99)

    channel, payload = publisher.calls[0]
    assert channel == "test:system-messages"
    assert json.loads(payload) == {"group_id": 7, "message_id": 99}
