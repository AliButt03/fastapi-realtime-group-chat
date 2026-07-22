import assert from "node:assert/strict";
import test from "node:test";

import type { Message } from "../lib/types";


// The tests provide a process-local public URL before importing configuration;
// they do not read or modify the project's real .env file.
process.env.NEXT_PUBLIC_API_BASE_URL = "https://api.example.com/api/v1";

const {
  getNewestMessageId,
  mergeMessagesById,
} = await import("../lib/messageState");
const { loadMessages } = await import("../lib/messages");
const {
  buildGroupWebSocketUrl,
  createAuthenticationEvent,
  createMessageSendEvent,
  createTypingStartEvent,
  createTypingStopEvent,
  parseServerEvent,
} = await import("../lib/websocket");


function message(id: number, groupId = 7): Message {
  return {
    id,
    group_id: groupId,
    sender_id: 1,
    content: `message-${id}`,
    message_type: "user",
    created_at: `2026-07-20T00:00:${String(id).padStart(2, "0")}Z`,
  };
}


test("WebSocket URL uses wss and never contains the JWT", () => {
  const url = buildGroupWebSocketUrl(7);
  assert.equal(url, "wss://api.example.com/api/v1/ws/groups/7");
  assert.doesNotMatch(url, /token|jwt|secret/i);

  assert.deepEqual(JSON.parse(createAuthenticationEvent("test-jwt")), {
    type: "auth.authenticate",
    token: "test-jwt",
  });
});


test("client message event follows the message.send contract", () => {
  assert.deepEqual(JSON.parse(createMessageSendEvent("Hello")), {
    type: "message.send",
    content: "Hello",
  });
});


test("client typing events contain no user-controlled identity", () => {
  assert.deepEqual(JSON.parse(createTypingStartEvent()), {
    type: "typing.start",
  });
  assert.deepEqual(JSON.parse(createTypingStopEvent()), {
    type: "typing.stop",
  });
});


test("valid server events are parsed and malformed events are rejected", () => {
  assert.deepEqual(
    parseServerEvent(JSON.stringify({ type: "connection.accepted", group_id: 7 })),
    { type: "connection.accepted", group_id: 7 },
  );
  assert.deepEqual(
    parseServerEvent(JSON.stringify({ type: "message.created", message: message(4) })),
    { type: "message.created", message: message(4) },
  );
  assert.deepEqual(
    parseServerEvent(JSON.stringify({
      type: "typing.changed",
      group_id: 7,
      user_id: 2,
      full_name: "Second User",
      is_typing: true,
    })),
    {
      type: "typing.changed",
      group_id: 7,
      user_id: 2,
      full_name: "Second User",
      is_typing: true,
    },
  );
  assert.equal(parseServerEvent("not-json"), null);
  assert.equal(
    parseServerEvent(JSON.stringify({ type: "message.created", message: {} })),
    null,
  );
});


test("message state deduplicates catch-up and WebSocket overlap", () => {
  const merged = mergeMessagesById(
    [message(2), message(4)],
    [message(3), message(4), message(5)],
  );
  assert.deepEqual(merged.map(({ id }) => id), [2, 3, 4, 5]);
  assert.equal(getNewestMessageId(merged), 5);
  assert.equal(getNewestMessageId([]), undefined);
});


test("REST keeps before_id history and after_id catch-up cursors", async () => {
  const originalFetch = globalThis.fetch;
  const originalWindow = Object.getOwnPropertyDescriptor(globalThis, "window");
  const requestedUrls: string[] = [];
  const requestedSignals: Array<AbortSignal | null | undefined> = [];

  Object.defineProperty(globalThis, "window", {
    configurable: true,
    value: { sessionStorage: { getItem: () => "test-token" } },
  });
  globalThis.fetch = (async (input, init) => {
    requestedUrls.push(String(input));
    requestedSignals.push(init?.signal);
    return new Response(JSON.stringify({ items: [], has_more: false }), {
      headers: { "content-type": "application/json" },
      status: 200,
    });
  }) as typeof fetch;

  try {
    const controller = new AbortController();
    await loadMessages(7, { afterId: 42, limit: 100, signal: controller.signal });
    await loadMessages(7, { beforeId: 11, limit: 50 });

    assert.match(requestedUrls[0], /groups\/7\/messages\?limit=100&after_id=42$/);
    assert.match(requestedUrls[1], /groups\/7\/messages\?limit=50&before_id=11$/);
    assert.equal(requestedSignals[0], controller.signal);
  } finally {
    globalThis.fetch = originalFetch;
    if (originalWindow) {
      Object.defineProperty(globalThis, "window", originalWindow);
    } else {
      Reflect.deleteProperty(globalThis, "window");
    }
  }
});
