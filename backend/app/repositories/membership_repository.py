from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models.group_member import GroupMember


class MembershipRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, *, group_id: int, user_id: int) -> GroupMember | None:
        statement = select(GroupMember).where(
            GroupMember.group_id == group_id,
            GroupMember.user_id == user_id,
        )
        return self.session.scalar(statement)

    def add(
        self,
        *,
        group_id: int,
        user_id: int,
        role: str,
    ) -> GroupMember:
        membership = GroupMember(
            group_id=group_id,
            user_id=user_id,
            role=role,
        )
        self.session.add(membership)
        self.session.flush()
        return membership
