import { Link, useParams, useSearchParams } from 'react-router-dom';
import { jobs } from '../api/endpoints';
import CandidateCard from '../components/CandidateCard';
import ContactCandidate from '../components/ContactCandidate';
import { EmptyState, ErrorState, Loading } from '../components/Feedback';
import { jobMeta } from '../components/JobCard';
import Pagination from '../components/Pagination';
import { useAsync } from '../hooks/useAsync';
import { usePageTitle } from '../hooks/usePageTitle';

const PAGE_SIZE = 10;

export default function RankedCandidates() {
  const { id } = useParams();
  const [params, setParams] = useSearchParams();
  const page = Number(params.get('page')) || 1;
  const job = useAsync((signal) => jobs.get(id, { signal }), [id]);
  const ranked = useAsync(
    (signal) => jobs.candidates(id, { page, page_size: PAGE_SIZE }, { signal }),
    [id, page],
  );
  usePageTitle(job.data ? `Candidates for ${job.data.job.title}` : 'Candidates');

  if (job.error?.status === 404 || ranked.error?.status === 404) {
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
      <h1>Candidates for {job.data.job.title}</h1>
      <p className="card-sub">{jobMeta(job.data.job)}</p>
      {ranked.loading && !ranked.data && <Loading label="Ranking candidates" />}
      {ranked.error && <ErrorState error={ranked.error} onRetry={ranked.reload} />}
      {ranked.data &&
        (ranked.data.total === 0 ? (
          <EmptyState title="No matching candidates yet">
            Nobody has a profile with at least one of the required skills. Check back later, or
            review the required skills for this job.
          </EmptyState>
        ) : (
          <section aria-busy={ranked.loading}>
            <p className="hint">
              {ranked.data.truncated
                ? `Showing the best ${ranked.data.total.toLocaleString()} candidates.`
                : `${ranked.data.total.toLocaleString()} candidates share at least one required skill.`}{' '}
              Skills that match this job are shaded.
            </p>
            <ul className="cards">
              {ranked.data.items.map(({ candidate, match }) => (
                <CandidateCard key={candidate.id} candidate={candidate} match={match}>
                  {job.data.job.status === 'open' && (
                    <ContactCandidate
                      jobId={id}
                      candidateId={candidate.id}
                      name={candidate.full_name}
                    />
                  )}
                </CandidateCard>
              ))}
            </ul>
            <Pagination
              page={ranked.data.page}
              totalPages={ranked.data.total_pages}
              total={ranked.data.total}
              onChange={(next) => setParams({ page: String(next) })}
            />
          </section>
        ))}
    </>
  );
}
