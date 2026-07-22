import asyncio
import logging
from collections.abc import Callable
from contextlib import suppress

from pydantic import ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError
from starlette.concurrency import run_in_threadpool

from ..db.session import SessionFactory
from ..repositories.message_repository import MessageRepository
from ..schemas.message import MessageRead
from ..schemas.notification import SummaryNotification
from ..schemas.websocket import MessageCreatedEvent
from .manager import ConnectionManager


logger = logging.getLogger(__name__)
MessageLoader = Callable[..., MessageRead | None]


def load_committed_message(
    *,
    notification: SummaryNotification,
    session_factory: SessionFactory,
) -> MessageRead | None:
    with session_factory() as session:
        message = MessageRepository(session).get_by_id_and_group(
            message_id=notification.message_id,
            group_id=notification.group_id,
        )
        if message is None:
            return None
        return MessageRead.model_validate(message)


async def process_summary_notification(
    payload: str | bytes,
    *,
    manager: ConnectionManager,
    session_factory: SessionFactory,
    message_loader: MessageLoader = load_committed_message,
) -> bool:
    try:
        notification = SummaryNotification.model_validate_json(payload)
    except ValidationError:
        logger.warning("Discarded an invalid Redis summary notification")
        return False

    # Pub/Sub is only a signal. Loading the committed PostgreSQL row prevents
    # workers from injecting uncommitted or fabricated message data into rooms.
    message = await run_in_threadpool(
        message_loader,
        notification=notification,
        session_factory=session_factory,
    )
    if message is None:
        logger.warning(
            "Summary notification referenced missing message %s in group %s",
            notification.message_id,
            notification.group_id,
        )
        return False

    event = MessageCreatedEvent(message=message)
    await manager.broadcast(
        notification.group_id,
        event.model_dump(mode="json"),
    )
    return True


class RedisSummarySubscriber:
    def __init__(
        self,
        *,
        redis_url: str,
        channel: str,
        manager: ConnectionManager,
        session_factory: SessionFactory,
    ) -> None:
        self.redis_url = redis_url
        self.channel = channel
        self.manager = manager
        self.session_factory = session_factory
        self._stopped = asyncio.Event()

    async def run(self) -> None:
        while not self._stopped.is_set():
            client = Redis.from_url(self.redis_url, decode_responses=True)
            pubsub = client.pubsub()
            try:
                await pubsub.subscribe(self.channel)
                while not self._stopped.is_set():
                    message = await pubsub.get_message(
                        ignore_subscribe_messages=True,
                        timeout=1.0,
                    )
                    if message is not None and message.get("type") == "message":
                        try:
                            await process_summary_notification(
                                message["data"],
                                manager=self.manager,
                                session_factory=self.session_factory,
                            )
                        except Exception:
                            # One bad notification or temporary DB failure must
                            # not permanently kill this API instance's listener.
                            logger.exception(
                                "Failed to process Redis summary notification"
                            )
            except (RedisError, OSError):
                logger.exception("Redis summary subscriber disconnected")
            finally:
                with suppress(RedisError, OSError):
                    await pubsub.aclose()
                with suppress(RedisError, OSError):
                    await client.aclose()

            if not self._stopped.is_set():
                try:
                    await asyncio.wait_for(self._stopped.wait(), timeout=2.0)
                except TimeoutError:
                    pass

    def stop(self) -> None:
        self._stopped.set()
