import { useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { applications, jobs } from '../api/endpoints';
import CandidateCard from '../components/CandidateCard';
import ContactCandidate from '../components/ContactCandidate';
import { Alert, EmptyState, ErrorState, Loading } from '../components/Feedback';
import { jobMeta } from '../components/JobCard';
import Pagination from '../components/Pagination';
import { useAsync } from '../hooks/useAsync';
import { usePageTitle } from '../hooks/usePageTitle';
import { APPLICANT_STATUS, formatDate } from '../utils/format';

const PAGE_SIZE = 10;

export default function Applicants() {
  const { id } = useParams();
  const [params, setParams] = useSearchParams();
  const page = Number(params.get('page')) || 1;
  const job = useAsync((signal) => jobs.get(id, { signal }), [id]);
  const list = useAsync(
    (signal) => applications.forJob(id, { page, page_size: PAGE_SIZE }, { signal }),
    [id, page],
  );
  const [failure, setFailure] = useState(null);
  const [busyId, setBusyId] = useState(null);
  usePageTitle(job.data ? `Applicants for ${job.data.job.title}` : 'Applicants');

  async function decide(applicationId, status) {
    setBusyId(applicationId);
    setFailure(null);
    try {
      await applications.decide(applicationId, status);
      list.reload();
    } catch (error) {
      setFailure(error.message);
    } finally {
      setBusyId(null);
    }
  }

  if (job.error?.status === 404 || list.error?.status === 404) {
    return (
      <div className="state">
        <h1>Job not found</h1>
        <Link to="/employer/jobs">Back to your jobs</Link>
      </div>
    );
  }
  if (job.loading && !job.data) return <Loading label="Loading the job" />;
  if (job.error) return <ErrorState error={job.error} onRetry={job.reload} />;

  return (
    <>
      <p>
        <Link to="/employer/jobs">Back to your jobs</Link>
      </p>
      <h1>Applicants for {job.data.job.title}</h1>
      <p className="card-sub">{jobMeta(job.data.job)}</p>
      {failure && <Alert>{failure}</Alert>}
      {list.loading && !list.data && <Loading label="Loading applicants" />}
      {list.error && <ErrorState error={list.error} onRetry={list.reload} />}
      {list.data &&
        (list.data.total === 0 ? (
          <EmptyState
            title="No applications yet"
            action={{ to: `/employer/jobs/${id}/candidates`, label: 'See matching candidates' }}
          >
            You can also write to candidates who match this job.
          </EmptyState>
        ) : (
          <section aria-busy={list.loading}>
            <p className="hint">Best match first. Skills that match this job are shaded.</p>
            <ul className="cards">
              {list.data.items.map((item) => (
                <CandidateCard key={item.id} candidate={item.candidate} match={item.match}>
                  <p>
                    Applied {formatDate(item.created_at)}. Status:{' '}
                    <strong>{APPLICANT_STATUS[item.status]}</strong>
                  </p>
                  {item.cover_note && <p className="description quote">{item.cover_note}</p>}
                  <div className="row-actions">
                    {item.status !== 'shortlisted' && (
                      <button
                        type="button"
                        className="button button-primary"
                        disabled={busyId === item.id}
                        onClick={() => decide(item.id, 'shortlisted')}
                      >
                        Shortlist
                      </button>
                    )}
                    {item.status !== 'rejected' && (
                      <button
                        type="button"
                        className="button button-danger-outline"
                        disabled={busyId === item.id}
                        onClick={() => decide(item.id, 'rejected')}
                      >
                        Reject
                      </button>
                    )}
                    <ContactCandidate
                      jobId={id}
                      candidateId={item.candidate.id}
                      name={item.candidate.full_name}
                      conversationId={item.conversation_id}
                    />
                  </div>
                </CandidateCard>
              ))}
            </ul>
            <Pagination
              page={list.data.page}
              totalPages={list.data.total_pages}
              total={list.data.total}
              onChange={(next) => setParams({ page: String(next) })}
            />
          </section>
        ))}
    </>
  );
}
