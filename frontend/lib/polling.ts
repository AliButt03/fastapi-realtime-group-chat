import { loadMessages } from "./messages";
import type { Message } from "./types";


export const MESSAGE_POLL_INTERVAL_MS = 10_000;


export function getNewestMessageId(messages: readonly Message[]): number | undefined {
  if (messages.length === 0) return undefined;
  return messages.reduce(
    (newestId, message) => Math.max(newestId, message.id),
    messages[0].id,
  );
}


export function mergeMessagesById(
  currentMessages: readonly Message[],
  incomingMessages: readonly Message[],
): Message[] {
  const messagesById = new Map(
    currentMessages.map((message) => [message.id, message]),
  );

  for (const message of incomingMessages) {
    if (!messagesById.has(message.id)) messagesById.set(message.id, message);
  }

  return [...messagesById.values()].sort((left, right) => left.id - right.id);
}


export async function pollForNewMessages(
  groupId: number,
  afterId: number | undefined,
  signal: AbortSignal,
): Promise<Message[]> {
  // This function makes the polling request flow explicit: the hook calls this
  // polling layer, which adds the cursor through messages.ts, while api.ts owns
  // the authenticated fetch to FastAPI.
  const page = await loadMessages(groupId, {
    afterId,
    limit: 100,
    signal,
  });
  return page.items;
}


export function isAbortError(error: unknown): boolean {
  return error instanceof Error && error.name === "AbortError";
}
