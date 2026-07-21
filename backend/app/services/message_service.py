from sqlalchemy.orm import Session

from ..models.message import Message
from ..repositories.group_repository import GroupRepository
from ..repositories.membership_repository import MembershipRepository
from ..repositories.message_repository import MessageRepository
from ..schemas.message import MessageCreate, MessagePage, MessageRead
from .acl_service import ACLService
from .group_service import GroupNotFoundError


class MessageService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.groups = GroupRepository(session)
        memberships = MembershipRepository(session)
        self.acl = ACLService(memberships)
        self.messages = MessageRepository(session)

    def create_message(
        self,
        *,
        group_id: int,
        sender_id: int,
        request: MessageCreate,
    ) -> Message:
        self.require_group_access(group_id=group_id, user_id=sender_id)
        try:
            message = self.messages.add_user_message(
                group_id=group_id,
                sender_id=sender_id,
                content=request.content,
            )
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise

        self.session.refresh(message)
        return message

    def list_messages(
        self,
        *,
        group_id: int,
        user_id: int,
        limit: int,
        before_id: int | None,
        after_id: int | None,
    ) -> MessagePage:
        self.require_group_access(group_id=group_id, user_id=user_id)
        messages, has_more = self.messages.list_for_group(
            group_id=group_id,
            limit=limit,
            before_id=before_id,
            after_id=after_id,
        )
        return MessagePage(
            items=[MessageRead.model_validate(message) for message in messages],
            has_more=has_more,
        )

    def require_group_access(self, *, group_id: int, user_id: int) -> None:
        """Verify group existence and membership without reading messages."""

        if self.groups.get_by_id(group_id) is None:
            raise GroupNotFoundError
        self.acl.require_group_member(group_id=group_id, user_id=user_id)
