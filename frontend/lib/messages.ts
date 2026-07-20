import { apiRequest } from "./api";
import type { Message, MessagePage } from "./types";


interface LoadMessageOptions {
  beforeId?: number;
  limit?: number;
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
  return apiRequest<MessagePage>(
    `/groups/${groupId}/messages?${parameters.toString()}`,
  );
}


export function sendMessage(groupId: number, content: string): Promise<Message> {
  return apiRequest<Message>(`/groups/${groupId}/messages`, {
    method: "POST",
    body: { content },
  });
}
