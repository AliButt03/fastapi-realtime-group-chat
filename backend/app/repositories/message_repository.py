from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from ..models.message import Message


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
