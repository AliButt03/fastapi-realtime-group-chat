import { apiRequest } from "./api.js";

export function listGroups() {
  return apiRequest("/groups");
}

export function createGroup(name) {
  return apiRequest("/groups", {
    method: "POST",
    body: { name },
  });
}

export function getGroup(groupId) {
  return apiRequest(`/groups/${groupId}`);
}

export function joinGroup(groupId) {
  return apiRequest(`/groups/${groupId}/join`, { method: "POST" });
}
