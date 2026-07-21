import { useEffect, useRef, useState } from "react";

import { getAccessToken } from "@/lib/api";
import { getNewestMessageId, mergeMessagesById } from "@/lib/messageState";
import { loadMessages } from "@/lib/messages";
import type { Message } from "@/lib/types";
import {
  buildGroupWebSocketUrl,
  createAuthenticationEvent,
  createMessageSendEvent,
  parseServerEvent,
  type ConnectionStatus,
} from "@/lib/websocket";


const MAX_RECONNECT_ATTEMPTS = 5;
const MAX_RECONNECT_DELAY_MS = 10_000;


interface UseGroupWebSocketOptions {
  groupId: number | null;
  enabled: boolean;
  messages: readonly Message[];
  onMessagesChange: (messages: Message[]) => void;
  onError: (error: unknown) => void;
}


interface GroupWebSocketController {
  connectionStatus: ConnectionStatus;
  sendMessage: (content: string) => boolean;
}


function isAbortError(error: unknown): boolean {
  return error instanceof Error && error.name === "AbortError";
}


export function useGroupWebSocket({
  groupId,
  enabled,
  messages,
  onMessagesChange,
  onError,
}: UseGroupWebSocketOptions): GroupWebSocketController {
  const [connectionStatus, setConnectionStatus] =
    useState<ConnectionStatus>("disconnected");
  const messagesRef = useRef(messages);
  const onMessagesChangeRef = useRef(onMessagesChange);
  const onErrorRef = useRef(onError);
  const socketRef = useRef<WebSocket | null>(null);
  const authenticatedRef = useRef(false);
  const runIdRef = useRef(0);

  useEffect(() => {
    messagesRef.current = messages;
  }, [messages]);

  useEffect(() => {
    onMessagesChangeRef.current = onMessagesChange;
  }, [onMessagesChange]);

  useEffect(() => {
    onErrorRef.current = onError;
  }, [onError]);

  useEffect(() => {
    if (!enabled || groupId === null) {
      return;
    }

    const activeGroupId = groupId;
    const runId = ++runIdRef.current;
    let stopped = false;
    let reconnectAttempts = 0;
    let reconnectTimer: ReturnType<typeof setTimeout> | undefined;
    let catchUpController: AbortController | null = null;

    function isCurrentRun(): boolean {
      return !stopped && runIdRef.current === runId;
    }

    async function catchUpMissedMessages(): Promise<void> {
      catchUpController?.abort();
      catchUpController = new AbortController();
      const afterId = getNewestMessageId(messagesRef.current);

      try {
        // This is one incremental REST synchronization after a socket joins,
        // not a polling fallback. It closes the gap between history loading
        // and room membership, and runs again only after a real reconnect.
        const page = await loadMessages(activeGroupId, {
          afterId,
          limit: 100,
          signal: catchUpController.signal,
        });
        if (!isCurrentRun()) return;

        const merged = mergeMessagesById(messagesRef.current, page.items);
        messagesRef.current = merged;
        onMessagesChangeRef.current(merged);
      } catch (error) {
        if (!isAbortError(error) && isCurrentRun()) onErrorRef.current(error);
      }
    }

    function scheduleReconnect(): void {
      reconnectAttempts += 1;
      if (reconnectAttempts > MAX_RECONNECT_ATTEMPTS) {
        setConnectionStatus("disconnected");
        onErrorRef.current(new Error("Realtime connection could not be restored."));
        return;
      }

      setConnectionStatus("reconnecting");
      const exponentialDelay = Math.min(
        1_000 * 2 ** (reconnectAttempts - 1),
        MAX_RECONNECT_DELAY_MS,
      );
      const delayWithJitter = exponentialDelay + Math.random() * 500;

      // This timer reconnects a broken event channel; it never performs a REST
      // request and is not the 10-second polling lifecycle from Phase 2.
      reconnectTimer = setTimeout(connect, delayWithJitter);
    }

    function connect(): void {
      if (!isCurrentRun()) return;
      const token = getAccessToken();
      if (!token) {
        setConnectionStatus("disconnected");
        onErrorRef.current(new Error("Log in again to connect to realtime chat."));
        return;
      }

      setConnectionStatus(reconnectAttempts > 0 ? "reconnecting" : "connecting");
      const socket = new WebSocket(buildGroupWebSocketUrl(activeGroupId));
      socketRef.current = socket;
      authenticatedRef.current = false;

      socket.onopen = () => {
        if (!isCurrentRun() || socketRef.current !== socket) return;
        setConnectionStatus("authenticating");
        socket.send(createAuthenticationEvent(token));
      };

      socket.onmessage = (browserEvent) => {
        if (!isCurrentRun() || socketRef.current !== socket) return;
        const event = parseServerEvent(browserEvent.data);
        if (!event) {
          onErrorRef.current(new Error("The server sent an invalid realtime event."));
          return;
        }

        if (event.type === "connection.accepted") {
          if (event.group_id !== activeGroupId) {
            socket.close(1008, "Wrong group accepted");
            return;
          }
          reconnectAttempts = 0;
          authenticatedRef.current = true;
          setConnectionStatus("connected");
          void catchUpMissedMessages();
          return;
        }

        if (event.type === "chat.error") {
          onErrorRef.current(new Error(event.detail));
          return;
        }

        // The lifecycle ID rejects old sockets, and this group check rejects a
        // malformed or misrouted event before it can enter the active chat.
        if (
          authenticatedRef.current
          && event.message.group_id === activeGroupId
        ) {
          const merged = mergeMessagesById(messagesRef.current, [event.message]);
          messagesRef.current = merged;
          onMessagesChangeRef.current(merged);
        }
      };

      socket.onclose = (event) => {
        if (socketRef.current === socket) socketRef.current = null;
        authenticatedRef.current = false;
        catchUpController?.abort();
        if (!isCurrentRun()) return;

        if (event.code === 1000 || event.code === 1008) {
          setConnectionStatus("disconnected");
          return;
        }
        scheduleReconnect();
      };
    }

    connect();

    return () => {
      // Changing groups, logout, and unmount all invalidate the run before the
      // old socket closes, preventing its events or catch-up response from
      // updating the next group's React state.
      stopped = true;
      runIdRef.current += 1;
      authenticatedRef.current = false;
      if (reconnectTimer !== undefined) clearTimeout(reconnectTimer);
      catchUpController?.abort();
      const socket = socketRef.current;
      socketRef.current = null;
      socket?.close(1000, "Client lifecycle ended");
    };
  }, [enabled, groupId]);

  function sendMessage(content: string): boolean {
    const normalizedContent = content.trim();
    const socket = socketRef.current;
    if (
      !authenticatedRef.current
      || !socket
      || socket.readyState !== WebSocket.OPEN
    ) {
      onErrorRef.current(new Error("Realtime chat is not connected yet."));
      return false;
    }
    if (!normalizedContent || normalizedContent.length > 4_000) {
      onErrorRef.current(new Error("Message content must be 1 to 4000 characters."));
      return false;
    }

    socket.send(createMessageSendEvent(normalizedContent));
    return true;
  }

  return {
    connectionStatus: enabled && groupId !== null
      ? connectionStatus
      : "disconnected",
    sendMessage,
  };
}
