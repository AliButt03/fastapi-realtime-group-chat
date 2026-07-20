from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from ..models.group import Group
from ..models.group_member import GroupMember


class GroupRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_id(self, group_id: int) -> Group | None:
        return self.session.get(Group, group_id)

    def list_all_for_user(self, user_id: int) -> list[tuple[Group, bool]]:
        statement = (
            select(Group, GroupMember.user_id.is_not(None))
            .outerjoin(
                GroupMember,
                and_(
                    GroupMember.group_id == Group.id,
                    GroupMember.user_id == user_id,
                ),
            )
            .order_by(Group.id)
        )
        return [
            (group, bool(is_member))
            for group, is_member in self.session.execute(statement).all()
        ]

    def add(self, *, name: str, created_by_id: int) -> Group:
        group = Group(name=name, created_by_id=created_by_id)
        self.session.add(group)
        self.session.flush()
        return group
