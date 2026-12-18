import { useServerReady } from '../hooks/useServerReady';

/** Holds the app back until the backend answers, with a clear message while it wakes up. */
export default function ServerGate({ children }) {
  const { ready, slow, attempts } = useServerReady();

  if (ready) return children;
  return (
    <div className="gate" role="status" aria-live="polite">
      <h1>Hireshelf</h1>
      {slow ? (
        <>
          <p>The server is waking up. This can take up to a minute after it has been idle.</p>
          <p className="hint">
            Still trying{attempts > 1 ? ` (attempt ${attempts})` : ''}. This page will continue by
            itself.
          </p>
        </>
      ) : (
        <p>Connecting...</p>
      )}
    </div>
  );
}
