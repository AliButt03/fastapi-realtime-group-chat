from typing import Annotated, NoReturn

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from ...db.session import get_db
from ...models.message import Message
from ...models.user import User
from ...schemas.message import MessageCreate, MessagePage, MessageRead
from ...services.acl_service import GroupMembershipRequiredError
from ...services.group_service import GroupNotFoundError
from ...services.message_service import MessageService
from ..deps import get_current_user


router = APIRouter(prefix="/groups/{group_id}/messages", tags=["messages"])


def raise_group_access_error(error: Exception) -> NoReturn:
    if isinstance(error, GroupNotFoundError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        ) from error
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Group membership is required",
    ) from error


@router.post("", response_model=MessageRead, status_code=status.HTTP_201_CREATED)
def create_message(
    group_id: int,
    request: MessageCreate,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> Message:
    try:
        return MessageService(session).create_message(
            group_id=group_id,
            sender_id=current_user.id,
            request=request,
        )
    except (GroupNotFoundError, GroupMembershipRequiredError) as error:
        raise_group_access_error(error)


@router.get("", response_model=MessagePage)
def list_messages(
    group_id: int,
    before_id: Annotated[int | None, Query(gt=0)] = None,
    after_id: Annotated[int | None, Query(gt=0)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> MessagePage:
    if before_id is not None and after_id is not None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Use either before_id or after_id, not both",
        )

    try:
        return MessageService(session).list_messages(
            group_id=group_id,
            user_id=current_user.id,
            limit=limit,
            before_id=before_id,
            after_id=after_id,
        )
    except (GroupNotFoundError, GroupMembershipRequiredError) as error:
        raise_group_access_error(error)
