from datetime import datetime

from sqlalchemy import Select, distinct, select
from sqlalchemy.orm import Session

from ..models.message import Message
from ..models.user import User


class MessageRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add_user_message(
        self,
        *,
        group_id: int,
        sender_id: int,
        content: str,
    ) -> Message:
        message = Message(
            group_id=group_id,
            sender_id=sender_id,
            content=content,
            message_type="user",
        )
        self.session.add(message)
        self.session.flush()
        return message

    def add_system_message(
        self,
        *,
        group_id: int,
        content: str,
        idempotency_key: str,
    ) -> Message:
        message = Message(
            group_id=group_id,
            sender_id=None,
            content=content,
            message_type="system",
            idempotency_key=idempotency_key,
        )
        self.session.add(message)
        self.session.flush()
        return message

    def get_by_idempotency_key(self, idempotency_key: str) -> Message | None:
        statement = select(Message).where(
            Message.idempotency_key == idempotency_key
        )
        return self.session.scalar(statement)

    def get_by_id_and_group(self, *, message_id: int, group_id: int) -> Message | None:
        statement = select(Message).where(
            Message.id == message_id,
            Message.group_id == group_id,
        )
        return self.session.scalar(statement)

    def list_active_group_ids(
        self,
        *,
        window_start: datetime,
        window_end: datetime,
    ) -> list[int]:
        statement = (
            select(distinct(Message.group_id))
            .where(
                Message.created_at >= window_start,
                Message.created_at < window_end,
                Message.message_type == "user",
            )
            .order_by(Message.group_id)
        )
        return list(self.session.scalars(statement).all())

    def list_user_messages_for_window(
        self,
        *,
        group_id: int,
        window_start: datetime,
        window_end: datetime,
        limit: int,
    ) -> tuple[list[tuple[Message, str | None]], bool]:
        statement = (
            select(Message, User.full_name)
            .outerjoin(User, User.id == Message.sender_id)
            .where(
                Message.group_id == group_id,
                Message.created_at >= window_start,
                Message.created_at < window_end,
                Message.message_type == "user",
            )
            .order_by(Message.created_at.asc(), Message.id.asc())
            .limit(limit + 1)
        )
        rows = list(self.session.execute(statement).all())
        has_more = len(rows) > limit
        return rows[:limit], has_more

    def list_for_group(
        self,
        *,
        group_id: int,
        limit: int,
        before_id: int | None = None,
        after_id: int | None = None,
    ) -> tuple[list[Message], bool]:
        statement = select(Message).where(Message.group_id == group_id)
        statement = self._apply_cursor_order(
            statement,
            before_id=before_id,
            after_id=after_id,
        ).limit(limit + 1)

        messages = list(self.session.scalars(statement).all())
        has_more = len(messages) > limit
        messages = messages[:limit]

        # History queries read newest-first for an efficient limited database
        # query, then reverse the small result so every API page is chronological.
        if after_id is None:
            messages.reverse()
        return messages, has_more

    @staticmethod
    def _apply_cursor_order(
        statement: Select[tuple[Message]],
        *,
        before_id: int | None,
        after_id: int | None,
    ) -> Select[tuple[Message]]:
        if after_id is not None:
            return statement.where(Message.id > after_id).order_by(Message.id.asc())
        if before_id is not None:
            statement = statement.where(Message.id < before_id)
        return statement.order_by(Message.id.desc())
