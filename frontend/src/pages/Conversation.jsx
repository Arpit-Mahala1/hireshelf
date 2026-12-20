import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { messages } from '../api/endpoints';
import { ErrorState, Loading } from '../components/Feedback';
import MessageForm from '../components/MessageForm';
import { usePageTitle } from '../hooks/usePageTitle';
import { notifyUnreadChanged } from '../hooks/useUnreadCount';
import { formatDateTime } from '../utils/format';

export const REFRESH_MS = 15_000;

function Thread({ id }) {
  const [thread, setThread] = useState(null);
  const [error, setError] = useState(null);
  const lastRead = useRef(0);
  usePageTitle(thread ? `Messages with ${thread.counterpart}` : 'Messages');

  // A failed refresh keeps what is on screen, so a draft reply is never thrown away.
  const load = useCallback(
    () =>
      messages
        .thread(id)
        .then(async (data) => {
          setThread(data);
          setError(null);
          const incoming = data.messages.filter((message) => !message.mine).at(-1);
          if (incoming && incoming.id > lastRead.current) {
            await messages.markRead(id);
            lastRead.current = incoming.id;
            notifyUnreadChanged();
          }
        })
        .catch(setError),
    [id],
  );

  useEffect(() => {
    load();
    const timer = setInterval(() => {
      if (document.visibilityState === 'visible') load();
    }, REFRESH_MS);
    return () => clearInterval(timer);
  }, [load]);

  if (!thread) {
    if (error?.status === 404) {
      return (
        <div className="state">
          <h1>Conversation not found</h1>
          <Link to="/messages">Back to messages</Link>
        </div>
      );
    }
    return error ? (
      <ErrorState error={error} onRetry={load} />
    ) : (
      <Loading label="Loading the conversation" />
    );
  }

  return (
    <div className="prose wide">
      <p>
        <Link to="/messages">Back to messages</Link>
      </p>
      <h1>{thread.counterpart}</h1>
      <p className="card-sub">
        About: {thread.job.title} at {thread.job.company}
        {thread.job.status === 'closed' && ' / Closed'}
      </p>
      <ol className="thread" aria-label="Messages">
        {thread.messages.map((message) => (
          <li key={message.id} className={message.mine ? 'bubble bubble-mine' : 'bubble'}>
            <p className="bubble-meta">
              {message.mine ? 'You' : thread.counterpart} / {formatDateTime(message.created_at)}
            </p>
            <p className="description">{message.body}</p>
          </li>
        ))}
      </ol>
      <MessageForm
        label="Your reply"
        submitLabel="Send reply"
        onSend={async (body) => {
          await messages.reply(id, body);
          await load();
        }}
      />
    </div>
  );
}

export default function Conversation() {
  const { id } = useParams();
  // A new key per conversation resets the thread and its refresh timer.
  return <Thread key={id} id={id} />;
}
