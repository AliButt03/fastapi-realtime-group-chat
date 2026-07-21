import { apiRequest } from "./api";
import type { MessagePage } from "./types";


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
    // Reconnect catch-up sends the newest ID already in React state as
    // after_id, returning only messages missed while the socket was offline.
    parameters.set("after_id", String(options.afterId));
  }
  return apiRequest<MessagePage>(
    `/groups/${groupId}/messages?${parameters.toString()}`,
    { signal: options.signal },
  );
}
