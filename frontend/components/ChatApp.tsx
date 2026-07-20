"use client";

import { useEffect, useState } from "react";

import { AuthPanel } from "./AuthPanel";
import { ChatPanel } from "./ChatPanel";
import { GroupSidebar } from "./GroupSidebar";
import { useMessagePolling } from "@/hooks/useMessagePolling";
import { ApiError } from "@/lib/api";
import {
  consumeGoogleLoginFragment,
  getCurrentUser,
  hasSession,
  login,
  logout as clearSession,
  registerAccount,
  startGoogleLogin,
} from "@/lib/auth";
import {
  createGroup,
  getGroup,
  joinGroup,
  listGroups,
} from "@/lib/groups";
import { loadMessages, sendMessage } from "@/lib/messages";
import type {
  Group,
  GroupListItem,
  LoginInput,
  Message,
  RegisterInput,
  User,
} from "@/lib/types";


interface StatusMessage {
  text: string;
  error: boolean;
}


export function ChatApp() {
  // ChatApp owns product state. Child components emit user intent; this
  // coordinator calls typed helpers, receives FastAPI responses, updates
  // React state, and lets React re-render the affected presentation component.
  const [user, setUser] = useState<User | null>(null);
  const [groups, setGroups] = useState<GroupListItem[]>([]);
  const [activeGroup, setActiveGroup] = useState<Group | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [hasOlderMessages, setHasOlderMessages] = useState(false);
  const [status, setStatus] = useState<StatusMessage | null>(null);
  const [busy, setBusy] = useState(false);
  const [restoringSession, setRestoringSession] = useState(true);

  function reportError(error: unknown): void {
    const text = error instanceof ApiError
      ? error.message
      : "An unexpected error occurred.";
    setStatus({ text, error: true });
  }

  // Opening a group enables the hook. Its response is already deduplicated,
  // so replacing this state causes ChatPanel to render only genuinely new
  // messages. Clearing the group on logout triggers the hook's abort cleanup.
  useMessagePolling({
    groupId: activeGroup?.id ?? null,
    enabled: user !== null && activeGroup !== null,
    messages,
    onMessagesChange: setMessages,
    onError: reportError,
  });

  async function perform(action: () => Promise<void>): Promise<boolean> {
    setBusy(true);
    setStatus(null);
    try {
      await action();
      return true;
    } catch (error) {
      reportError(error);
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function loadAuthenticatedApplication(): Promise<void> {
    const currentUser = await getCurrentUser();
    const availableGroups = await listGroups();
    setUser(currentUser);
    setGroups(availableGroups);
  }

  useEffect(() => {
    let cancelled = false;

    async function restoreSession(): Promise<void> {
      // Local login leaves a JWT in sessionStorage. Google login first returns
      // it through the URL fragment; consumeGoogleLoginFragment moves it into
      // the same storage path before /auth/me restores application identity.
      consumeGoogleLoginFragment();
      if (!hasSession()) {
        if (!cancelled) setRestoringSession(false);
        return;
      }

      try {
        const currentUser = await getCurrentUser();
        const availableGroups = await listGroups();
        if (!cancelled) {
          setUser(currentUser);
          setGroups(availableGroups);
        }
      } catch (error) {
        clearSession();
        if (!cancelled) reportError(error);
      } finally {
        if (!cancelled) setRestoringSession(false);
      }
    }

    void restoreSession();
    return () => {
      cancelled = true;
    };
  }, []);

  async function handleRegister(input: RegisterInput): Promise<boolean> {
    return perform(async () => {
      await registerAccount(input);
      setStatus({ text: "Account created. You can now log in.", error: false });
    });
  }

  async function handleLogin(input: LoginInput): Promise<boolean> {
    return perform(async () => {
      await login(input);
      await loadAuthenticatedApplication();
      setStatus({ text: "Logged in successfully.", error: false });
    });
  }

  function handleLogout(): void {
    clearSession();
    setUser(null);
    setGroups([]);
    setActiveGroup(null);
    setMessages([]);
    setHasOlderMessages(false);
    setStatus({ text: "You have been logged out.", error: false });
  }

  async function handleRefreshGroups(): Promise<void> {
    await perform(async () => {
      setGroups(await listGroups());
    });
  }

  async function loadGroupConversation(groupId: number): Promise<void> {
    const selectedGroup = await getGroup(groupId);
    const page = await loadMessages(groupId);
    setActiveGroup(selectedGroup);
    setMessages(page.items);
    setHasOlderMessages(page.has_more);
  }

  async function handleChooseGroup(group: GroupListItem): Promise<void> {
    await perform(async () => {
      if (!group.is_member) {
        await joinGroup(group.id);
        setGroups(await listGroups());
      }
      await loadGroupConversation(group.id);
    });
  }

  async function handleCreateGroup(name: string): Promise<boolean> {
    return perform(async () => {
      const created = await createGroup(name);
      setGroups(await listGroups());
      await loadGroupConversation(created.id);
    });
  }

  async function handleReloadMessages(): Promise<void> {
    if (!activeGroup) return;
    await perform(async () => {
      const page = await loadMessages(activeGroup.id);
      setMessages(page.items);
      setHasOlderMessages(page.has_more);
    });
  }

  async function handleLoadOlder(): Promise<void> {
    if (!activeGroup || messages.length === 0) return;
    await perform(async () => {
      const page = await loadMessages(activeGroup.id, {
        beforeId: messages[0].id,
      });
      // Older results are prepended. ID deduplication protects the UI if the
      // same cursor is requested twice because of a repeated user action.
      setMessages((currentMessages) => {
        const knownIds = new Set(currentMessages.map((message) => message.id));
        const olderMessages = page.items.filter((message) => !knownIds.has(message.id));
        return [...olderMessages, ...currentMessages];
      });
      setHasOlderMessages(page.has_more);
    });
  }

  async function handleSendMessage(content: string): Promise<boolean> {
    if (!activeGroup) return false;
    return perform(async () => {
      const created = await sendMessage(activeGroup.id, content);
      setMessages((currentMessages) => [...currentMessages, created]);
    });
  }

  if (restoringSession) {
    return <main className="loading-state">Restoring your session…</main>;
  }

  return (
    <>
      <header className="site-header">
        <div>
          <p className="eyebrow">Phase 2 · REST polling</p>
          <h1>FastAPI Group Chat</h1>
        </div>
        {user && (
          <div className="user-menu">
            <span>{user.full_name} · {user.email}</span>
            <button
              className="button button-secondary"
              type="button"
              onClick={handleLogout}
            >
              Log out
            </button>
          </div>
        )}
      </header>

      <main className="page-shell">
        {status && (
          <div
            className={`status${status.error ? " error" : ""}`}
            role="status"
            aria-live="polite"
          >
            {status.text}
          </div>
        )}

        {!user ? (
          <AuthPanel
            busy={busy}
            onRegister={handleRegister}
            onLogin={handleLogin}
            onGoogleLogin={startGoogleLogin}
          />
        ) : (
          <section className="chat-layout" aria-label="Group chat">
            <GroupSidebar
              groups={groups}
              activeGroupId={activeGroup?.id ?? null}
              busy={busy}
              onCreate={handleCreateGroup}
              onChoose={handleChooseGroup}
              onRefresh={handleRefreshGroups}
            />
            <ChatPanel
              group={activeGroup}
              messages={messages}
              currentUserId={user.id}
              hasOlderMessages={hasOlderMessages}
              busy={busy}
              onLoadOlder={handleLoadOlder}
              onReload={handleReloadMessages}
              onSend={handleSendMessage}
            />
          </section>
        )}
      </main>
    </>
  );
}
