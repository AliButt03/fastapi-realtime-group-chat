from typing import Protocol

from redis import Redis

from ..core.config import Settings
from ..schemas.notification import SummaryNotification


class Publisher(Protocol):
    def publish(self, channel: str, message: str) -> int: ...

    def close(self) -> None: ...


class NotificationService:
    def __init__(
        self,
        *,
        channel: str,
        publisher: Publisher,
        owns_publisher: bool = False,
    ) -> None:
        self.channel = channel
        self.publisher = publisher
        self.owns_publisher = owns_publisher

    @classmethod
    def from_settings(cls, settings: Settings) -> "NotificationService":
        publisher = Redis.from_url(
            settings.celery_broker_url,
            decode_responses=True,
        )
        return cls(
            channel=settings.redis_notification_channel,
            publisher=publisher,
            owns_publisher=True,
        )

    def publish_summary(self, *, group_id: int, message_id: int) -> None:
        # The notification carries identifiers only. Each API instance reloads
        # the committed row from PostgreSQL before broadcasting it locally.
        payload = SummaryNotification(
            group_id=group_id,
            message_id=message_id,
        )
        self.publisher.publish(self.channel, payload.model_dump_json())

    def close(self) -> None:
        if self.owns_publisher:
            self.publisher.close()
