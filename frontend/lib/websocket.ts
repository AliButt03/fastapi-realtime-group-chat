import { WEBSOCKET_BASE_URL } from "./config";
import type { Message } from "./types";


export type ConnectionStatus =
  | "disconnected"
  | "connecting"
  | "authenticating"
  | "connected"
  | "reconnecting";

export interface ConnectionAcceptedEvent {
  type: "connection.accepted";
  group_id: number;
}

export interface MessageCreatedEvent {
  type: "message.created";
  message: Message;
}

export interface ChatErrorEvent {
  type: "chat.error";
  code: string;
  detail: string;
}

export interface TypingChangedEvent {
  type: "typing.changed";
  group_id: number;
  user_id: number;
  full_name: string;
  is_typing: boolean;
}

export interface TypingUser {
  userId: number;
  fullName: string;
}

export type ServerEvent =
  | ConnectionAcceptedEvent
  | MessageCreatedEvent
  | TypingChangedEvent
  | ChatErrorEvent;


function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}


function isMessage(value: unknown): value is Message {
  return isRecord(value)
    && typeof value.id === "number"
    && typeof value.group_id === "number"
    && (typeof value.sender_id === "number" || value.sender_id === null)
    && typeof value.content === "string"
    && (value.message_type === "user" || value.message_type === "system")
    && typeof value.created_at === "string";
}


export function parseServerEvent(rawData: unknown): ServerEvent | null {
  if (typeof rawData !== "string") return null;

  let value: unknown;
  try {
    value = JSON.parse(rawData);
  } catch {
    return null;
  }
  if (!isRecord(value) || typeof value.type !== "string") return null;

  if (value.type === "connection.accepted" && typeof value.group_id === "number") {
    return { type: value.type, group_id: value.group_id };
  }
  if (value.type === "message.created" && isMessage(value.message)) {
    return { type: value.type, message: value.message };
  }
  if (
    value.type === "typing.changed"
    && typeof value.group_id === "number"
    && typeof value.user_id === "number"
    && typeof value.full_name === "string"
    && typeof value.is_typing === "boolean"
  ) {
    return {
      type: value.type,
      group_id: value.group_id,
      user_id: value.user_id,
      full_name: value.full_name,
      is_typing: value.is_typing,
    };
  }
  if (
    value.type === "chat.error"
    && typeof value.code === "string"
    && typeof value.detail === "string"
  ) {
    return { type: value.type, code: value.code, detail: value.detail };
  }
  return null;
}


export function buildGroupWebSocketUrl(groupId: number): string {
  // Authentication is deliberately absent from this URL. The token travels
  // only in the first event after the WebSocket transport has opened.
  return `${WEBSOCKET_BASE_URL}/ws/groups/${groupId}`;
}


export function createAuthenticationEvent(token: string): string {
  return JSON.stringify({ type: "auth.authenticate", token });
}


export function createMessageSendEvent(content: string): string {
  return JSON.stringify({ type: "message.send", content });
}


export function createTypingStartEvent(): string {
  return JSON.stringify({ type: "typing.start" });
}


export function createTypingStopEvent(): string {
  return JSON.stringify({ type: "typing.stop" });
}
