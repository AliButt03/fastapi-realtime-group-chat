from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models.group import Group
from ..models.group_member import GroupMember
from ..repositories.group_repository import GroupRepository
from ..repositories.membership_repository import MembershipRepository
from ..schemas.group import GroupCreate
from .acl_service import ACLService


class GroupNotFoundError(Exception):
    pass


class GroupService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.groups = GroupRepository(session)
        self.memberships = MembershipRepository(session)
        self.acl = ACLService(self.memberships)

    def create_group(self, request: GroupCreate, creator_id: int) -> Group:
        try:
            group = self.groups.add(
                name=request.name,
                created_by_id=creator_id,
            )
            self.memberships.add(
                group_id=group.id,
                user_id=creator_id,
                role="owner",
            )
            # Group creation and owner membership must commit together; a group
            # without an authorized owner would be unusable.
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise

        self.session.refresh(group)
        return group

    def list_groups(self, user_id: int) -> list[tuple[Group, bool]]:
        return self.groups.list_all_for_user(user_id)

    def get_group_for_member(self, group_id: int, user_id: int) -> Group:
        group = self.groups.get_by_id(group_id)
        if group is None:
            raise GroupNotFoundError
        self.acl.require_group_member(group_id=group_id, user_id=user_id)
        return group

    def join_group(self, group_id: int, user_id: int) -> GroupMember:
        if self.groups.get_by_id(group_id) is None:
            raise GroupNotFoundError

        existing = self.memberships.get(group_id=group_id, user_id=user_id)
        if existing is not None:
            return existing

        membership = self.memberships.add(
            group_id=group_id,
            user_id=user_id,
            role="member",
        )
        try:
            self.session.commit()
        except IntegrityError as error:
            self.session.rollback()
            constraint_name = getattr(
                getattr(error.orig, "diag", None),
                "constraint_name",
                None,
            )
            if constraint_name == "pk_group_members":
                concurrent_membership = self.memberships.get(
                    group_id=group_id,
                    user_id=user_id,
                )
                if concurrent_membership is not None:
                    return concurrent_membership
            raise

        self.session.refresh(membership)
        return membership
