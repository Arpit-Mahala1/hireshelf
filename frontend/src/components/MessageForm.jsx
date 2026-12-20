import { useState } from 'react';
import Field from './Field';
import { Alert } from './Feedback';

export const MAX_MESSAGE = 2000;

/** A text box and a send button. The text is kept if sending fails, so nothing is lost. */
export default function MessageForm({ label, submitLabel = 'Send', onSend }) {
  const [body, setBody] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);

  async function submit(event) {
    event.preventDefault();
    setSending(true);
    setError(null);
    try {
      await onSend(body);
      setBody('');
    } catch (failure) {
      setError(failure.fieldErrors?.body ?? failure.message);
    } finally {
      setSending(false);
    }
  }

  return (
    <form className="message-form" onSubmit={submit}>
      {error && <Alert>{error}</Alert>}
      <Field label={label}>
        {(props) => (
          <textarea
            {...props}
            rows={3}
            maxLength={MAX_MESSAGE}
            required
            value={body}
            onChange={(event) => setBody(event.target.value)}
          />
        )}
      </Field>
      <button type="submit" className="button button-primary" disabled={sending || !body.trim()}>
        {sending ? 'Sending...' : submitLabel}
      </button>
    </form>
  );
}
