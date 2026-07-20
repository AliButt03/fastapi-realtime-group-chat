import assert from "node:assert/strict";
import test from "node:test";

import type { Message } from "../lib/types";


// polling.ts follows the production request chain into config.ts at import
// time. The test supplies only a safe process-local URL; it does not read or
// modify the project's real .env file.
process.env.NEXT_PUBLIC_API_BASE_URL = "http://localhost:8000/api/v1";

const {
  getNewestMessageId,
  mergeMessagesById,
} = await import("../lib/polling");
const { loadMessages } = await import("../lib/messages");


function message(id: number, content = `message-${id}`): Message {
  return {
    id,
    group_id: 1,
    sender_id: 1,
    content,
    message_type: "user",
    created_at: `2026-07-20T00:00:${String(id).padStart(2, "0")}Z`,
  };
}


test("the newest message ID becomes the after_id polling cursor", () => {
  assert.equal(getNewestMessageId([]), undefined);
  assert.equal(getNewestMessageId([message(8), message(3), message(12)]), 12);
});


test("new messages are deduplicated and returned in chronological ID order", () => {
  const existingMessage = message(2, "existing copy");
  const merged = mergeMessagesById(
    [existingMessage, message(4)],
    [message(3), message(4, "duplicate response"), message(5)],
  );

  assert.deepEqual(merged.map(({ id }) => id), [2, 3, 4, 5]);
  assert.equal(merged.find(({ id }) => id === 4)?.content, "message-4");
});


test("an empty polling response preserves the current messages", () => {
  const current = [message(1), message(2)];
  assert.deepEqual(mergeMessagesById(current, []), current);
});


test("message requests forward after_id, before_id, and AbortSignal", async () => {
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
