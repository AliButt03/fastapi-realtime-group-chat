import { apiRequest } from "./api.js";

export function loadMessages(groupId, options = {}) {
  const parameters = new URLSearchParams();
  parameters.set("limit", String(options.limit ?? 50));
  if (options.beforeId !== undefined) {
    parameters.set("before_id", String(options.beforeId));
  }
  if (options.afterId !== undefined) {
    parameters.set("after_id", String(options.afterId));
  }
  return apiRequest(`/groups/${groupId}/messages?${parameters}`);
}

export function sendMessage(groupId, content) {
  return apiRequest(`/groups/${groupId}/messages`, {
    method: "POST",
    body: { content },
  });
}
