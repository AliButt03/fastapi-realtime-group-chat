import type { Message } from "./types";


export function getNewestMessageId(
  messages: readonly Message[],
): number | undefined {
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
