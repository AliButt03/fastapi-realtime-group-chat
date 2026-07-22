from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .message import MessageCreate, MessageRead


class WebSocketEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AuthenticateEvent(WebSocketEvent):
    type: Literal["auth.authenticate"]
    token: str = Field(min_length=1)


class MessageSendEvent(MessageCreate, WebSocketEvent):
    type: Literal["message.send"]


class TypingStartEvent(WebSocketEvent):
    type: Literal["typing.start"]


class TypingStopEvent(WebSocketEvent):
    type: Literal["typing.stop"]


class ConnectionAcceptedEvent(WebSocketEvent):
    type: Literal["connection.accepted"] = "connection.accepted"
    group_id: int


class MessageCreatedEvent(WebSocketEvent):
    type: Literal["message.created"] = "message.created"
    message: MessageRead


class TypingChangedEvent(WebSocketEvent):
    type: Literal["typing.changed"] = "typing.changed"
    group_id: int
    user_id: int
    full_name: str
    is_typing: bool


class ChatErrorEvent(WebSocketEvent):
    type: Literal["chat.error"] = "chat.error"
    code: str
    detail: str
