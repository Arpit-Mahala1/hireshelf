import { Link, useSearchParams } from 'react-router-dom';
import { messages } from '../api/endpoints';
import { EmptyState, ErrorState, Loading } from '../components/Feedback';
import Pagination from '../components/Pagination';
import { useAuth } from '../context/AuthContext';
import { useAsync } from '../hooks/useAsync';
import { usePageTitle } from '../hooks/usePageTitle';
import { formatDateTime } from '../utils/format';

const PAGE_SIZE = 20;

export default function Messages() {
  usePageTitle('Messages');
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const page = Number(params.get('page')) || 1;
  const { data, error, loading, reload } = useAsync(
    (signal) => messages.inbox({ page, page_size: PAGE_SIZE }, { signal }),
    [page],
  );

  if (loading && !data) return <Loading label="Loading your messages" />;
  if (error) return <ErrorState error={error} onRetry={reload} />;

  return (
    <>
      <h1>Messages</h1>
      {data.total === 0 ? (
        <EmptyState title="No messages yet">
          {user?.role === 'employer'
            ? 'Open the applicants or matching candidates of a job to write to someone.'
            : 'When an employer writes to you, the conversation appears here.'}
        </EmptyState>
      ) : (
        <>
          <ul className="cards">
            {data.items.map((item) => (
              <li className="card" key={item.id}>
                <h2 className="card-title">
                  <Link to={`/messages/${item.id}`}>
                    {item.counterpart} / {item.job.title}
                  </Link>
                  {item.unread > 0 && <span className="badge">{item.unread} new</span>}
                </h2>
                <p className="card-sub">{formatDateTime(item.last_message_at)}</p>
                <p className="preview">{item.last_message}</p>
              </li>
            ))}
          </ul>
          <Pagination
            page={data.page}
            totalPages={data.total_pages}
            total={data.total}
            onChange={(next) => setParams({ page: String(next) })}
          />
        </>
      )}
    </>
  );
}
