import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { applications } from '../api/endpoints';
import ConfirmButton from '../components/ConfirmButton';
import { Alert, EmptyState, ErrorState, Loading } from '../components/Feedback';
import Pagination from '../components/Pagination';
import { useAsync } from '../hooks/useAsync';
import { usePageTitle } from '../hooks/usePageTitle';
import { MY_STATUS, formatDate } from '../utils/format';

const PAGE_SIZE = 15;

export default function MyApplications() {
  usePageTitle('My applications');
  const [params, setParams] = useSearchParams();
  const page = Number(params.get('page')) || 1;
  const { data, error, loading, reload } = useAsync(
    (signal) => applications.mine({ page, page_size: PAGE_SIZE }, { signal }),
    [page],
  );
  const [notice, setNotice] = useState(null);
  const [busyId, setBusyId] = useState(null);

  async function withdraw(id) {
    setBusyId(id);
    setNotice(null);
    try {
      await applications.withdraw(id);
      setNotice({ kind: 'success', text: 'Application withdrawn.' });
      reload();
    } catch (failure) {
      setNotice({ kind: 'error', text: failure.message });
    } finally {
      setBusyId(null);
    }
  }

  if (loading && !data) return <Loading label="Loading your applications" />;
  if (error) return <ErrorState error={error} onRetry={reload} />;

  return (
    <>
      <h1>My applications</h1>
      {notice && <Alert kind={notice.kind}>{notice.text}</Alert>}
      {data.total === 0 ? (
        <EmptyState title="No applications yet" action={{ to: '/jobs', label: 'Find jobs' }}>
          Open a job and choose Apply. It will be listed here with its status.
        </EmptyState>
      ) : (
        <>
          <ul className="cards">
            {data.items.map((item) => (
              <li className="card" key={item.id}>
                <h2 className="card-title">
                  {item.job.status === 'open' ? (
                    <Link to={`/jobs/${item.job.id}`}>{item.job.title}</Link>
                  ) : (
                    item.job.title
                  )}
                </h2>
                <p className="card-sub">
                  {item.job.company} / Applied {formatDate(item.created_at)}
                  {item.job.status === 'closed' && ' / Job closed'}
                </p>
                <p>
                  Status: <strong>{MY_STATUS[item.status]}</strong>
                </p>
                {item.cover_note && <p className="description quote">{item.cover_note}</p>}
                <div className="row-actions">
                  {item.conversation_id && (
                    <Link className="button" to={`/messages/${item.conversation_id}`}>
                      Read messages
                    </Link>
                  )}
                  {(item.status === 'applied' || item.status === 'shortlisted') && (
                    <ConfirmButton
                      label="Withdraw"
                      question="Withdraw this application?"
                      confirmLabel="Yes, withdraw"
                      busy={busyId === item.id}
                      onConfirm={() => withdraw(item.id)}
                    />
                  )}
                </div>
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
