import type { FormEvent } from "react";

import type { GroupListItem } from "@/lib/types";


interface GroupSidebarProps {
  groups: GroupListItem[];
  activeGroupId: number | null;
  busy: boolean;
  onCreate: (name: string) => Promise<boolean>;
  onChoose: (group: GroupListItem) => Promise<void>;
  onRefresh: () => Promise<void>;
}


export function GroupSidebar({
  groups,
  activeGroupId,
  busy,
  onCreate,
  onChoose,
  onRefresh,
}: GroupSidebarProps) {
  async function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const succeeded = await onCreate(String(data.get("name")));
    if (succeeded) form.reset();
  }

  return (
    <aside className="groups-panel card">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">Community</p>
          <h2>Groups</h2>
        </div>
        <button
          className="icon-button"
          type="button"
          aria-label="Refresh groups"
          disabled={busy}
          onClick={() => void onRefresh()}
        >
          ↻
        </button>
      </div>

      <form className="inline-form" onSubmit={handleCreate}>
        <label className="sr-only" htmlFor="group-name">New group name</label>
        <input
          id="group-name"
          name="name"
          maxLength={120}
          placeholder="New group name"
          required
        />
        <button className="button button-primary" type="submit" disabled={busy}>
          Create
        </button>
      </form>

      <div className="groups-list">
        {groups.length === 0 ? (
          <p className="empty-state">No groups exist yet.</p>
        ) : groups.map((group) => (
          <div
            className={`group-row${group.id === activeGroupId ? " active" : ""}`}
            key={group.id}
          >
            <span className="group-name">{group.name}</span>
            <button
              className="button button-secondary"
              type="button"
              disabled={busy}
              onClick={() => void onChoose(group)}
            >
              {group.is_member ? "Open" : "Join"}
            </button>
          </div>
        ))}
      </div>
    </aside>
  );
}
