import { Link } from 'react-router-dom';

export function Alert({ kind = 'error', children }) {
  const className = `alert alert-${kind}`;
  // "alert" interrupts a screen reader, so it is reserved for errors; the rest use "status".
  return kind === 'error' ? (
    <div className={className} role="alert">
      {children}
    </div>
  ) : (
    <div className={className} role="status">
      {children}
    </div>
  );
}

export function Loading({ label = 'Loading' }) {
  return (
    <p className="loading" role="status">
      {label}...
    </p>
  );
}

export function ErrorState({ error, onRetry }) {
  return (
    <div className="state">
      <Alert>{error?.message ?? 'Something went wrong.'}</Alert>
      {onRetry && (
        <button type="button" className="button" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}

export function EmptyState({ title, children, action }) {
  return (
    <div className="state empty">
      <h2>{title}</h2>
      {children && <p>{children}</p>}
      {action && (
        <Link className="button button-primary" to={action.to}>
          {action.label}
        </Link>
      )}
    </div>
  );
}
