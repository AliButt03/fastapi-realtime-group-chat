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


class ConnectionAcceptedEvent(WebSocketEvent):
    type: Literal["connection.accepted"] = "connection.accepted"
    group_id: int


class MessageCreatedEvent(WebSocketEvent):
    type: Literal["message.created"] = "message.created"
    message: MessageRead


class ChatErrorEvent(WebSocketEvent):
    type: Literal["chat.error"] = "chat.error"
    code: str
    detail: str
