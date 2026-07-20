from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ...db.session import get_db
from ...models.group import Group
from ...models.group_member import GroupMember
from ...models.user import User
from ...schemas.group import (
    GroupCreate,
    GroupListItem,
    GroupMembershipRead,
    GroupRead,
)
from ...services.acl_service import GroupMembershipRequiredError
from ...services.group_service import GroupNotFoundError, GroupService
from ..deps import get_current_user


router = APIRouter(prefix="/groups", tags=["groups"])


def group_not_found_error() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Group not found",
    )


@router.post("", response_model=GroupRead, status_code=status.HTTP_201_CREATED)
def create_group(
    request: GroupCreate,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> Group:
    return GroupService(session).create_group(request, current_user.id)


@router.get("", response_model=list[GroupListItem])
def list_groups(
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> list[GroupListItem]:
    groups = GroupService(session).list_groups(current_user.id)
    return [
        GroupListItem(
            id=group.id,
            name=group.name,
            created_by_id=group.created_by_id,
            created_at=group.created_at,
            is_member=is_member,
        )
        for group, is_member in groups
    ]


@router.get("/{group_id}", response_model=GroupRead)
def get_group(
    group_id: int,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> Group:
    try:
        return GroupService(session).get_group_for_member(
            group_id,
            current_user.id,
        )
    except GroupNotFoundError as error:
        raise group_not_found_error() from error
    except GroupMembershipRequiredError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Group membership is required",
        ) from error


@router.post("/{group_id}/join", response_model=GroupMembershipRead)
def join_group(
    group_id: int,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> GroupMember:
    try:
        return GroupService(session).join_group(group_id, current_user.id)
    except GroupNotFoundError as error:
        raise group_not_found_error() from error
