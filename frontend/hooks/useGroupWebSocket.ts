import { useEffect, useRef, useState } from "react";

import { getAccessToken } from "@/lib/api";
import { getNewestMessageId, mergeMessagesById } from "@/lib/messageState";
import { loadMessages } from "@/lib/messages";
import type { Message } from "@/lib/types";
import {
  buildGroupWebSocketUrl,
  createAuthenticationEvent,
  createMessageSendEvent,
  createTypingStartEvent,
  createTypingStopEvent,
  parseServerEvent,
  type ConnectionStatus,
  type TypingUser,
} from "@/lib/websocket";


const MAX_RECONNECT_ATTEMPTS = 5;
const MAX_RECONNECT_DELAY_MS = 10_000;
const TYPING_REFRESH_INTERVAL_MS = 1_000;
const TYPING_STOP_DELAY_MS = 1_500;
const REMOTE_TYPING_EXPIRY_MS = 3_000;


interface UseGroupWebSocketOptions {
  groupId: number | null;
  enabled: boolean;
  currentUserId: number | null;
  messages: readonly Message[];
  onMessagesChange: (messages: Message[]) => void;
  onError: (error: unknown) => void;
}


interface GroupWebSocketController {
  connectionStatus: ConnectionStatus;
  sendMessage: (content: string) => boolean;
  typingUsers: TypingUser[];
  updateTyping: (content: string) => void;
  stopTyping: () => void;
}


function isAbortError(error: unknown): boolean {
  return error instanceof Error && error.name === "AbortError";
}


export function useGroupWebSocket({
  groupId,
  enabled,
  currentUserId,
  messages,
  onMessagesChange,
  onError,
}: UseGroupWebSocketOptions): GroupWebSocketController {
  const [connectionStatus, setConnectionStatus] =
    useState<ConnectionStatus>("disconnected");
  const [typingUsers, setTypingUsers] = useState<TypingUser[]>([]);
  const messagesRef = useRef(messages);
  const onMessagesChangeRef = useRef(onMessagesChange);
  const onErrorRef = useRef(onError);
  const socketRef = useRef<WebSocket | null>(null);
  const authenticatedRef = useRef(false);
  const runIdRef = useRef(0);
  const localTypingRef = useRef(false);
  const lastTypingRefreshRef = useRef(0);
  const typingStopTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const remoteTypingTimersRef = useRef(
    new Map<number, ReturnType<typeof setTimeout>>(),
  );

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
    const remoteTypingTimers = remoteTypingTimersRef.current;

    function isCurrentRun(): boolean {
      return !stopped && runIdRef.current === runId;
    }

    function removeRemoteTypingUser(userId: number): void {
      const timer = remoteTypingTimers.get(userId);
      if (timer !== undefined) clearTimeout(timer);
      remoteTypingTimers.delete(userId);
      setTypingUsers((current) => current.filter((user) => user.userId !== userId));
    }

    function refreshRemoteTypingUser(user: TypingUser): void {
      const previousTimer = remoteTypingTimers.get(user.userId);
      if (previousTimer !== undefined) clearTimeout(previousTimer);

      setTypingUsers((current) => [
        ...current.filter((item) => item.userId !== user.userId),
        user,
      ]);
      // A lost typing.stop event must not leave a permanent indicator. Each
      // typing.start refresh extends this short client-side safety timeout.
      const timer = setTimeout(
        () => removeRemoteTypingUser(user.userId),
        REMOTE_TYPING_EXPIRY_MS,
      );
      remoteTypingTimers.set(user.userId, timer);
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

        if (event.type === "typing.changed") {
          if (
            !authenticatedRef.current
            || event.group_id !== activeGroupId
            || event.user_id === currentUserId
          ) return;

          if (event.is_typing) {
            refreshRemoteTypingUser({
              userId: event.user_id,
              fullName: event.full_name,
            });
          } else {
            removeRemoteTypingUser(event.user_id);
          }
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
        localTypingRef.current = false;
        lastTypingRefreshRef.current = 0;
        if (typingStopTimerRef.current !== null) {
          clearTimeout(typingStopTimerRef.current);
          typingStopTimerRef.current = null;
        }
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
      const socket = socketRef.current;
      if (
        localTypingRef.current
        && authenticatedRef.current
        && socket?.readyState === WebSocket.OPEN
      ) {
        socket.send(createTypingStopEvent());
      }
      localTypingRef.current = false;
      lastTypingRefreshRef.current = 0;
      if (typingStopTimerRef.current !== null) {
        clearTimeout(typingStopTimerRef.current);
        typingStopTimerRef.current = null;
      }
      for (const timer of remoteTypingTimers.values()) {
        clearTimeout(timer);
      }
      remoteTypingTimers.clear();
      setTypingUsers([]);
      authenticatedRef.current = false;
      if (reconnectTimer !== undefined) clearTimeout(reconnectTimer);
      catchUpController?.abort();
      socketRef.current = null;
      socket?.close(1000, "Client lifecycle ended");
    };
  }, [currentUserId, enabled, groupId]);

  function stopTyping(): void {
    if (typingStopTimerRef.current !== null) {
      clearTimeout(typingStopTimerRef.current);
      typingStopTimerRef.current = null;
    }

    const socket = socketRef.current;
    if (
      localTypingRef.current
      && authenticatedRef.current
      && socket?.readyState === WebSocket.OPEN
    ) {
      socket.send(createTypingStopEvent());
    }
    localTypingRef.current = false;
    lastTypingRefreshRef.current = 0;
  }

  function updateTyping(content: string): void {
    if (!content.trim()) {
      stopTyping();
      return;
    }

    const socket = socketRef.current;
    if (
      !authenticatedRef.current
      || !socket
      || socket.readyState !== WebSocket.OPEN
    ) return;

    const now = Date.now();
    if (
      !localTypingRef.current
      || now - lastTypingRefreshRef.current >= TYPING_REFRESH_INTERVAL_MS
    ) {
      socket.send(createTypingStartEvent());
      localTypingRef.current = true;
      lastTypingRefreshRef.current = now;
    }

    if (typingStopTimerRef.current !== null) {
      clearTimeout(typingStopTimerRef.current);
    }
    // Debouncing avoids sending typing.stop between ordinary keystrokes. A
    // start refresh is throttled separately so long typing sessions stay live.
    typingStopTimerRef.current = setTimeout(stopTyping, TYPING_STOP_DELAY_MS);
  }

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

    stopTyping();
    socket.send(createMessageSendEvent(normalizedContent));
    return true;
  }

  return {
    connectionStatus: enabled && groupId !== null
      ? connectionStatus
      : "disconnected",
    sendMessage,
    typingUsers,
    updateTyping,
    stopTyping,
  };
}
