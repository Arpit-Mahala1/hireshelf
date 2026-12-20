import { useEffect, useState } from 'react';
import { messages } from '../api/endpoints';

const EVENT = 'hireshelf:unread';
const REFRESH_MS = 60_000;

/** Call after marking messages as read, so the header updates at once. */
export const notifyUnreadChanged = () => window.dispatchEvent(new Event(EVENT));

/**
 * Unread messages for the signed-in user. Checked on each page change, once a minute while the
 * tab is visible, and after a conversation is read. A failed check is ignored: the number is a
 * hint, and must not break the header.
 */
export function useUnreadCount(userId, path) {
  const [count, setCount] = useState({ userId: null, unread: 0 });

  useEffect(() => {
    if (!userId) return undefined;
    let cancelled = false;
    const check = () =>
      messages
        .unread()
        .then(({ unread }) => {
          if (!cancelled) setCount({ userId, unread });
        })
        .catch(() => {});

    check();
    const timer = setInterval(() => {
      if (document.visibilityState === 'visible') check();
    }, REFRESH_MS);
    window.addEventListener(EVENT, check);
    return () => {
      cancelled = true;
      clearInterval(timer);
      window.removeEventListener(EVENT, check);
    };
  }, [userId, path]);

  // Never show the previous account's number after switching users.
  return userId && count.userId === userId ? count.unread : 0;
}
