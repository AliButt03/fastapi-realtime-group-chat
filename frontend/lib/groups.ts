import { apiRequest } from "./api";
import type { Group, GroupListItem } from "./types";


export function listGroups(): Promise<GroupListItem[]> {
  return apiRequest<GroupListItem[]>("/groups");
}


export function createGroup(name: string): Promise<Group> {
  return apiRequest<Group>("/groups", {
    method: "POST",
    body: { name },
  });
}


export function getGroup(groupId: number): Promise<Group> {
  return apiRequest<Group>(`/groups/${groupId}`);
}


export function joinGroup(groupId: number): Promise<void> {
  return apiRequest<void>(`/groups/${groupId}/join`, { method: "POST" });
}
