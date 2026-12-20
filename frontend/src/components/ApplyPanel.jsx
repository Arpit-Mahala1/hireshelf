import { useState } from 'react';
import { Link } from 'react-router-dom';
import { applications } from '../api/endpoints';
import { MY_STATUS, formatDate } from '../utils/format';
import ConfirmButton from './ConfirmButton';
import { Alert } from './Feedback';
import Field from './Field';

/** On a job page: apply, or see and withdraw the application already sent. */
export default function ApplyPanel({ job, application, hasProfile, onChange }) {
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  async function run(action) {
    setBusy(true);
    setError(null);
    try {
      await action();
      onChange();
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  const sent = application && application.status !== 'withdrawn';
  let body;
  if (sent) {
    body = (
      <>
        <p>
          You applied on {formatDate(application.created_at)}. Status:{' '}
          <strong>{MY_STATUS[application.status]}</strong>
        </p>
        <div className="row-actions">
          {application.conversation_id && (
            <Link className="button" to={`/messages/${application.conversation_id}`}>
              Read messages
            </Link>
          )}
          {application.status !== 'rejected' && (
            <ConfirmButton
              label="Withdraw application"
              question="Withdraw this application?"
              confirmLabel="Yes, withdraw"
              busy={busy}
              onConfirm={() => run(() => applications.withdraw(application.id))}
            />
          )}
        </div>
      </>
    );
  } else if (job.status !== 'open') {
    body = <p>This job is closed and no longer takes applications.</p>;
  } else if (!hasProfile) {
    body = (
      <p>
        <Link to="/profile">Create your profile</Link> to apply for this job.
      </p>
    );
  } else {
    body = (
      <form
        onSubmit={(event) => {
          event.preventDefault();
          run(() => applications.apply(job.id, note));
        }}
      >
        {application && <p className="hint">You withdrew an earlier application.</p>}
        <Field
          label="Note to the employer (optional)"
          hint="They also see your name, skills, experience and locations. Your email stays private."
        >
          {(props) => (
            <textarea
              {...props}
              rows={4}
              maxLength={2000}
              value={note}
              onChange={(event) => setNote(event.target.value)}
            />
          )}
        </Field>
        <button type="submit" className="button button-primary" disabled={busy}>
          {busy ? 'Applying...' : 'Apply for this job'}
        </button>
      </form>
    );
  }

  return (
    <section className="panel" aria-label="Your application">
      <h2 className="panel-title">Your application</h2>
      {error && <Alert>{error}</Alert>}
      {body}
    </section>
  );
}
