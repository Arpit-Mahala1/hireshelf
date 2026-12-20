import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { jobs } from '../api/endpoints';
import ConfirmButton from '../components/ConfirmButton';
import { Alert, EmptyState, ErrorState, Loading } from '../components/Feedback';
import { JOB_TYPE_LABEL } from '../components/JobCard';
import Pagination from '../components/Pagination';
import { useAsync } from '../hooks/useAsync';
import { usePageTitle } from '../hooks/usePageTitle';
import { formatDate } from '../utils/format';

const PAGE_SIZE = 15;

export default function EmployerJobs() {
  usePageTitle('My jobs');
  const [params, setParams] = useSearchParams();
  const page = Number(params.get('page')) || 1;
  const { data, error, loading, reload } = useAsync(
    (signal) => jobs.mine({ page, page_size: PAGE_SIZE }, { signal }),
    [page],
  );
  const [notice, setNotice] = useState(null);
  const [busyId, setBusyId] = useState(null);

  async function act(id, action, message) {
    setBusyId(id);
    setNotice(null);
    try {
      await action(id);
      setNotice({ kind: 'success', text: message });
      reload();
    } catch (failure) {
      setNotice({ kind: 'error', text: failure.message });
    } finally {
      setBusyId(null);
    }
  }

  if (loading && !data) return <Loading label="Loading your jobs" />;
  if (error) return <ErrorState error={error} onRetry={reload} />;

  return (
    <>
      <div className="page-head">
        <h1>My jobs</h1>
        <Link className="button button-primary" to="/employer/jobs/new">
          Post a job
        </Link>
      </div>
      {notice && <Alert kind={notice.kind}>{notice.text}</Alert>}
      {data.total === 0 ? (
        <EmptyState
          title="No jobs yet"
          action={{ to: '/employer/jobs/new', label: 'Post your first job' }}
        >
          Once you post a job, candidates are ranked against it automatically.
        </EmptyState>
      ) : (
        <>
          <div className="table-wrap">
            <table className="table">
              <caption className="visually-hidden">Your job openings</caption>
              <thead>
                <tr>
                  <th scope="col">Title</th>
                  <th scope="col">Status</th>
                  <th scope="col">Type</th>
                  <th scope="col">Location</th>
                  <th scope="col">Posted</th>
                  <th scope="col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((job) => (
                  <tr key={job.id}>
                    <th scope="row">
                      <Link to={`/jobs/${job.id}`}>{job.title}</Link>
                    </th>
                    <td>{job.status === 'open' ? 'Open' : 'Closed'}</td>
                    <td>{JOB_TYPE_LABEL[job.job_type]}</td>
                    <td>{job.is_remote ? 'Remote' : (job.location?.label ?? '-')}</td>
                    <td>{formatDate(job.created_at)}</td>
                    <td>
                      <div className="row-actions">
                        <Link className="button" to={`/employer/jobs/${job.id}/candidates`}>
                          Candidates
                        </Link>
                        <Link className="button" to={`/employer/jobs/${job.id}/applicants`}>
                          Applicants
                        </Link>
                        <Link className="button" to={`/employer/jobs/${job.id}/edit`}>
                          Edit
                        </Link>
                        {job.status === 'open' && (
                          <ConfirmButton
                            label="Close"
                            question="Close this job?"
                            confirmLabel="Yes, close"
                            busy={busyId === job.id}
                            onConfirm={() => act(job.id, jobs.close, 'Job closed.')}
                          />
                        )}
                        <ConfirmButton
                          label="Delete"
                          question="Delete this job for good?"
                          confirmLabel="Yes, delete"
                          busy={busyId === job.id}
                          onConfirm={() => act(job.id, jobs.remove, 'Job deleted.')}
                        />
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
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
