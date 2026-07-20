import { apiRequest } from "./api";
import type { Message, MessagePage } from "./types";


interface LoadMessageOptions {
  beforeId?: number;
  afterId?: number;
  limit?: number;
  signal?: AbortSignal;
}


export function loadMessages(
  groupId: number,
  options: LoadMessageOptions = {},
): Promise<MessagePage> {
  const parameters = new URLSearchParams({
    limit: String(options.limit ?? 50),
  });
  if (options.beforeId !== undefined) {
    // The oldest message currently in React state becomes before_id. FastAPI
    // uses it as a PostgreSQL cursor and returns only the next older page.
    parameters.set("before_id", String(options.beforeId));
  }
  if (options.afterId !== undefined) {
    // Polling sends the newest ID already in React state as after_id, so the
    // REST endpoint returns only messages created after that cursor.
    parameters.set("after_id", String(options.afterId));
  }
  return apiRequest<MessagePage>(
    `/groups/${groupId}/messages?${parameters.toString()}`,
    { signal: options.signal },
  );
}


export function sendMessage(groupId: number, content: string): Promise<Message> {
  return apiRequest<Message>(`/groups/${groupId}/messages`, {
    method: "POST",
    body: { content },
  });
}
