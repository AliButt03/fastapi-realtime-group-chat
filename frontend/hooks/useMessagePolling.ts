import { useEffect, useRef } from "react";

import {
  getNewestMessageId,
  isAbortError,
  mergeMessagesById,
  MESSAGE_POLL_INTERVAL_MS,
  pollForNewMessages,
} from "@/lib/polling";
import type { Message } from "@/lib/types";


interface UseMessagePollingOptions {
  groupId: number | null;
  enabled: boolean;
  messages: readonly Message[];
  onMessagesChange: (messages: Message[]) => void;
  onError: (error: unknown) => void;
  intervalMs?: number;
}


export function useMessagePolling({
  groupId,
  enabled,
  messages,
  onMessagesChange,
  onError,
  intervalMs = MESSAGE_POLL_INTERVAL_MS,
}: UseMessagePollingOptions): void {
  const messagesRef = useRef(messages);
  const onMessagesChangeRef = useRef(onMessagesChange);
  const onErrorRef = useRef(onError);
  const runIdRef = useRef(0);

  useEffect(() => {
    messagesRef.current = messages;
  }, [messages]);

  useEffect(() => {
    onMessagesChangeRef.current = onMessagesChange;
  }, [onMessagesChange]);

  useEffect(() => {
    onErrorRef.current = onError;
  }, [onError]);

  useEffect(() => {
    if (!enabled || groupId === null) return;

    const runId = ++runIdRef.current;
    let timeoutId: ReturnType<typeof setTimeout> | undefined;
    let activeController: AbortController | null = null;
    let stopped = false;

    async function poll(): Promise<void> {
      if (stopped || runIdRef.current !== runId || groupId === null) return;

      activeController = new AbortController();
      const afterId = getNewestMessageId(messagesRef.current);

      try {
        // afterId is the newest message already rendered. The request travels
        // polling.ts -> messages.ts -> api.ts -> FastAPI and returns only newer
        // rows, which are deduplicated before replacing React message state.
        const incomingMessages = await pollForNewMessages(
          groupId,
          afterId,
          activeController.signal,
        );

        if (stopped || runIdRef.current !== runId) return;
        if (incomingMessages.length > 0) {
          const mergedMessages = mergeMessagesById(
            messagesRef.current,
            incomingMessages,
          );
          messagesRef.current = mergedMessages;
          onMessagesChangeRef.current(mergedMessages);
        }
      } catch (error) {
        if (!isAbortError(error) && !stopped && runIdRef.current === runId) {
          onErrorRef.current(error);
        }
      } finally {
        activeController = null;

        // Recursive setTimeout schedules only after this request settles. A
        // setInterval could start a second fetch when a request lasts longer
        // than ten seconds; React Query/SWR would obscure this learning flow.
        if (!stopped && runIdRef.current === runId) {
          timeoutId = setTimeout(() => void poll(), intervalMs);
        }
      }
    }

    // History is loaded once when the group opens, so the first poll waits one
    // interval instead of immediately repeating that REST request.
    timeoutId = setTimeout(() => void poll(), intervalMs);

    return () => {
      // Logout, group changes, and component cleanup all rerun this effect's
      // cleanup. Clearing the timer prevents a future request; abort plus the
      // run ID prevents an in-flight stale response from updating another chat.
      stopped = true;
      runIdRef.current += 1;
      if (timeoutId !== undefined) clearTimeout(timeoutId);
      activeController?.abort();
    };
  }, [enabled, groupId, intervalMs]);
}
