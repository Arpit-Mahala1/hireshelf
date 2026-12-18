import { useEffect, useState } from 'react';

/**
 * Runs an async function when its dependencies change and tracks loading and error state.
 * Responses from superseded calls are ignored, so fast typing or paging cannot show stale data.
 * `load` receives an AbortSignal and should pass it to the request. Dependencies must be
 * primitives (strings, numbers), which is how they are compared.
 *
 * While a new request is in flight, `data` keeps the previous result so lists do not flash
 * empty between pages; `loading` is true and `error` is cleared.
 */
export function useAsync(load, deps) {
  const [reloads, setReloads] = useState(0);
  const [result, setResult] = useState({ key: null, data: null, error: null });
  const key = [...deps, reloads].join('|');

  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setResult({ key, data, error: null });
      })
      .catch((error) => {
        if (!controller.signal.aborted) setResult({ key, data: null, error });
      });
    return () => controller.abort();
    // `load` is a new closure each render; the key already captures what it depends on.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  const loading = result.key !== key;
  return {
    data: result.data,
    error: loading ? null : result.error,
    loading,
    reload: () => setReloads((value) => value + 1),
  };
}
