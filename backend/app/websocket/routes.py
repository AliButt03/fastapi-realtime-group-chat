import asyncio
import logging
from dataclasses import dataclass
from typing import NoReturn, cast

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from ..api.deps import resolve_current_user
from ..core.config import Settings, get_settings
from ..db.session import SessionFactory, get_session_factory
from ..schemas.message import MessageRead
from ..schemas.websocket import (
    AuthenticateEvent,
    ChatErrorEvent,
    ConnectionAcceptedEvent,
    MessageCreatedEvent,
    MessageSendEvent,
    TypingChangedEvent,
    TypingStartEvent,
    TypingStopEvent,
)
from ..services.acl_service import GroupMembershipRequiredError
from ..services.group_service import GroupNotFoundError
from ..services.message_service import MessageService
from .manager import ConnectionManager


router = APIRouter(prefix="/ws/groups", tags=["websocket"])
logger = logging.getLogger(__name__)
AUTHENTICATION_TIMEOUT_SECONDS = 10


@dataclass(frozen=True)
class AuthenticatedSocketUser:
    id: int
    full_name: str


def authenticate_and_authorize(
    *,
    token: str,
    group_id: int,
    settings: Settings,
    session_factory: SessionFactory,
) -> AuthenticatedSocketUser:
    with session_factory() as session:
        user = resolve_current_user(token, session, settings)
        MessageService(session).require_group_access(
            group_id=group_id,
            user_id=user.id,
        )
        return AuthenticatedSocketUser(id=user.id, full_name=user.full_name)


def persist_message(
    *,
    group_id: int,
    user_id: int,
    event: MessageSendEvent,
    session_factory: SessionFactory,
) -> MessageRead:
    with session_factory() as session:
        message = MessageService(session).create_message(
            group_id=group_id,
            sender_id=user_id,
            request=event,
        )
        # Convert the committed ORM row before the short-lived session closes.
        return MessageRead.model_validate(message)


async def send_error(
    websocket: WebSocket,
    *,
    code: str,
    detail: str,
) -> None:
    event = ChatErrorEvent(code=code, detail=detail)
    await websocket.send_json(event.model_dump(mode="json"))


async def reject_connection(
    websocket: WebSocket,
    *,
    code: str,
    detail: str,
) -> NoReturn:
    await send_error(websocket, code=code, detail=detail)
    await websocket.close(code=1008, reason=detail)
    raise WebSocketDisconnect(code=1008, reason=detail)


async def broadcast_typing_change(
    *,
    manager: ConnectionManager,
    websocket: WebSocket,
    group_id: int,
    user: AuthenticatedSocketUser,
    is_typing: bool,
) -> None:
    event = TypingChangedEvent(
        group_id=group_id,
        user_id=user.id,
        full_name=user.full_name,
        is_typing=is_typing,
    )
    await manager.broadcast(
        group_id,
        event.model_dump(mode="json"),
        exclude=websocket,
    )


@router.websocket("/{group_id}")
async def group_websocket(
    websocket: WebSocket,
    group_id: int,
    settings: Settings = Depends(get_settings),
    session_factory: SessionFactory = Depends(get_session_factory),
) -> None:
    # Browsers must complete the transport handshake before they can send the
    # JWT event. The socket is not joined to a room until authentication and
    # group membership have both succeeded below.
    await websocket.accept()
    manager = cast(ConnectionManager, websocket.app.state.websocket_manager)
    joined_room = False
    user: AuthenticatedSocketUser | None = None
    is_typing = False

    try:
        try:
            payload = await asyncio.wait_for(
                websocket.receive_json(),
                timeout=AUTHENTICATION_TIMEOUT_SECONDS,
            )
            authentication = AuthenticateEvent.model_validate(payload)
            user = await run_in_threadpool(
                authenticate_and_authorize,
                token=authentication.token,
                group_id=group_id,
                settings=settings,
                session_factory=session_factory,
            )
        except TimeoutError:
            await reject_connection(
                websocket,
                code="authentication_timeout",
                detail="Authentication was not received in time",
            )
        except (ValueError, ValidationError):
            await reject_connection(
                websocket,
                code="invalid_authentication_event",
                detail="The first event must be auth.authenticate",
            )
        except HTTPException:
            await reject_connection(
                websocket,
                code="invalid_credentials",
                detail="Could not validate credentials",
            )
        except GroupNotFoundError:
            await reject_connection(
                websocket,
                code="group_not_found",
                detail="Group not found",
            )
        except GroupMembershipRequiredError:
            await reject_connection(
                websocket,
                code="membership_required",
                detail="Group membership is required",
            )

        manager.join(group_id, websocket)
        joined_room = True
        accepted = ConnectionAcceptedEvent(group_id=group_id)
        await websocket.send_json(accepted.model_dump(mode="json"))

        while True:
            try:
                payload = await websocket.receive_json()
                event_type = payload.get("type") if isinstance(payload, dict) else None
                if event_type == "typing.start":
                    TypingStartEvent.model_validate(payload)
                    is_typing = True
                    await broadcast_typing_change(
                        manager=manager,
                        websocket=websocket,
                        group_id=group_id,
                        user=user,
                        is_typing=True,
                    )
                    continue
                if event_type == "typing.stop":
                    TypingStopEvent.model_validate(payload)
                    if is_typing:
                        await broadcast_typing_change(
                            manager=manager,
                            websocket=websocket,
                            group_id=group_id,
                            user=user,
                            is_typing=False,
                        )
                    is_typing = False
                    continue
                message_event = MessageSendEvent.model_validate(payload)
            except (ValueError, ValidationError, AttributeError):
                await send_error(
                    websocket,
                    code="invalid_message",
                    detail=(
                        "Send message.send with valid content or a valid typing event"
                    ),
                )
                continue

            if is_typing:
                await broadcast_typing_change(
                    manager=manager,
                    websocket=websocket,
                    group_id=group_id,
                    user=user,
                    is_typing=False,
                )
                is_typing = False

            try:
                # MessageService commits and refreshes the row before control
                # returns. Broadcasting afterward ensures clients never render
                # a live message that failed to reach PostgreSQL.
                message = await run_in_threadpool(
                    persist_message,
                    group_id=group_id,
                    user_id=user.id,
                    event=message_event,
                    session_factory=session_factory,
                )
            except (GroupNotFoundError, GroupMembershipRequiredError):
                await reject_connection(
                    websocket,
                    code="access_revoked",
                    detail="Group access is no longer available",
                )
            except Exception:
                logger.exception("WebSocket message persistence failed")
                await send_error(
                    websocket,
                    code="server_error",
                    detail="The message could not be saved",
                )
                await websocket.close(code=1011, reason="Message persistence failed")
                return

            created = MessageCreatedEvent(message=message)
            await manager.broadcast(
                group_id,
                created.model_dump(mode="json"),
            )
    except WebSocketDisconnect:
        pass
    finally:
        if joined_room:
            if is_typing and user is not None:
                await broadcast_typing_change(
                    manager=manager,
                    websocket=websocket,
                    group_id=group_id,
                    user=user,
                    is_typing=False,
                )
            manager.leave(group_id, websocket)
