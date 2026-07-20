from ..models.group_member import GroupMember
from ..repositories.membership_repository import MembershipRepository


class GroupMembershipRequiredError(Exception):
    pass


class ACLService:
    def __init__(self, memberships: MembershipRepository) -> None:
        self.memberships = memberships

    def require_group_member(
        self,
        *,
        group_id: int,
        user_id: int,
    ) -> GroupMember:
        # Authentication establishes identity; this separate lookup establishes
        # whether that identity may access this specific group.
        membership = self.memberships.get(group_id=group_id, user_id=user_id)
        if membership is None:
            raise GroupMembershipRequiredError
        return membership
