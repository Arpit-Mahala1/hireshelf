import { useEffect, useState } from 'react';
import { API_URL } from '../api/client';

const ATTEMPT_TIMEOUT_MS = 10_000;

/**
 * Polls /health until the backend answers. Free hosting puts idle servers to sleep, and the
 * first request after that can take a minute, so the UI needs to wait instead of failing.
 * `slow` turns true when the first attempt is taking noticeably long.
 */
export function useServerReady({ intervalMs = 3000, slowAfterMs = 2500 } = {}) {
  const [state, setState] = useState({ ready: false, slow: false, attempts: 0 });

  useEffect(() => {
    let cancelled = false;
    let attempts = 0;
    const slowTimer = setTimeout(() => {
      if (!cancelled) setState((previous) => ({ ...previous, slow: true }));
    }, slowAfterMs);

    async function poll() {
      while (!cancelled) {
        attempts += 1;
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), ATTEMPT_TIMEOUT_MS);
        try {
          const response = await fetch(`${API_URL}/health`, { signal: controller.signal });
          if (response.ok) {
            if (!cancelled) setState({ ready: true, slow: false, attempts });
            return;
          }
        } catch {
          // Not up yet. Keep trying.
        } finally {
          clearTimeout(timeout);
        }
        if (!cancelled) setState((previous) => ({ ...previous, attempts }));
        await new Promise((resolve) => setTimeout(resolve, intervalMs));
      }
    }
    poll();

    return () => {
      cancelled = true;
      clearTimeout(slowTimer);
    };
  }, [intervalMs, slowAfterMs]);

  return state;
}
