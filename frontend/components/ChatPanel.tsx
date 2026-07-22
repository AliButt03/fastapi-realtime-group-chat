import type { ChangeEvent, FormEvent } from "react";

import type { Group, Message } from "@/lib/types";
import type { ConnectionStatus, TypingUser } from "@/lib/websocket";


interface ChatPanelProps {
  group: Group | null;
  messages: Message[];
  currentUserId: number;
  hasOlderMessages: boolean;
  busy: boolean;
  connectionStatus: ConnectionStatus;
  typingUsers: TypingUser[];
  onLoadOlder: () => Promise<void>;
  onReload: () => Promise<void>;
  onSend: (content: string) => Promise<boolean>;
  onDraftChange: (content: string) => void;
  onTypingStop: () => void;
}


function formatTypingUsers(users: TypingUser[]): string | null {
  if (users.length === 1) return `${users[0].fullName} is typing…`;
  if (users.length === 2) {
    return `${users[0].fullName} and ${users[1].fullName} are typing…`;
  }
  if (users.length > 2) return `${users.length} people are typing…`;
  return null;
}


export function ChatPanel({
  group,
  messages,
  currentUserId,
  hasOlderMessages,
  busy,
  connectionStatus,
  typingUsers,
  onLoadOlder,
  onReload,
  onSend,
  onDraftChange,
  onTypingStop,
}: ChatPanelProps) {
  async function handleSend(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const succeeded = await onSend(String(data.get("content")));
    if (succeeded) {
      onTypingStop();
      form.reset();
    }
  }

  const typingLabel = formatTypingUsers(typingUsers);

  return (
    <section className="messages-panel card">
      <div className="panel-heading message-heading">
        <div>
          <p className="eyebrow">Current conversation</p>
          <h2>{group?.name ?? "Choose a group"}</h2>
          {group && <p className="eyebrow">Realtime: {connectionStatus}</p>}
        </div>
        <button
          className="button button-secondary"
          type="button"
          disabled={!group || busy}
          onClick={() => void onReload()}
        >
          Reload messages
        </button>
      </div>

      {!group ? (
        <div className="empty-state">
          Select an existing group or create a new one to begin.
        </div>
      ) : (
        <>
          <div className="conversation">
            <button
              className="button button-quiet load-older"
              type="button"
              disabled={!hasOlderMessages || busy}
              onClick={() => void onLoadOlder()}
            >
              {hasOlderMessages ? "Load older messages" : "No older messages"}
            </button>

            {messages.length === 0 ? (
              <p className="empty-state">No messages yet. Start the conversation.</p>
            ) : (
              <ol className="messages-list" aria-live="polite">
                {messages.map((message) => (
                  <li
                    className={`message${message.sender_id === currentUserId ? " mine" : ""}`}
                    key={message.id}
                  >
                    <div className="message-meta">
                      <span>
                        {message.sender_id === null
                          ? "System"
                          : message.sender_id === currentUserId
                            ? "You"
                            : `User ${message.sender_id}`}
                      </span>
                      <time dateTime={message.created_at}>
                        {new Date(message.created_at).toLocaleString()}
                      </time>
                    </div>
                    <p className="message-content">{message.content}</p>
                  </li>
                ))}
              </ol>
            )}
          </div>

          <p className="typing-indicator" aria-live="polite">
            {typingLabel ?? "\u00a0"}
          </p>
          <form className="message-form" onSubmit={handleSend}>
            <label className="sr-only" htmlFor="message-content">Message</label>
            <textarea
              id="message-content"
              name="content"
              maxLength={4000}
              rows={2}
              onChange={(event: ChangeEvent<HTMLTextAreaElement>) => {
                onDraftChange(event.currentTarget.value);
              }}
              onBlur={onTypingStop}
              placeholder="Write a message…"
              required
            />
            <button
              className="button button-primary"
              type="submit"
              disabled={busy || connectionStatus !== "connected"}
            >
              Send
            </button>
          </form>
        </>
      )}
    </section>
  );
}
