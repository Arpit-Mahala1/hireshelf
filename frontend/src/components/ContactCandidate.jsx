import { useState } from 'react';
import { Link } from 'react-router-dom';
import { messages } from '../api/endpoints';
import MessageForm from './MessageForm';

/** The employer's way to write to one candidate about one job. */
export default function ContactCandidate({ jobId, candidateId, name, conversationId = null }) {
  const [open, setOpen] = useState(false);
  const [sentTo, setSentTo] = useState(null);

  if (conversationId) {
    return (
      <Link className="button" to={`/messages/${conversationId}`}>
        Open conversation with {name}
      </Link>
    );
  }
  if (sentTo) {
    return (
      <p className="hint" role="status">
        Message sent. <Link to={`/messages/${sentTo}`}>View conversation</Link>
      </p>
    );
  }
  if (!open) {
    return (
      <button type="button" className="button" onClick={() => setOpen(true)}>
        Message {name}
      </button>
    );
  }
  return (
    <MessageForm
      label={`Message to ${name}`}
      submitLabel="Send message"
      onSend={async (body) => {
        const sent = await messages.contact(jobId, candidateId, body);
        setSentTo(sent.conversation_id);
      }}
    />
  );
}
