import { Link, useParams } from 'react-router-dom';
import { jobs } from '../api/endpoints';
import ApplyPanel from '../components/ApplyPanel';
import { ErrorState, Loading } from '../components/Feedback';
import { jobMeta } from '../components/JobCard';
import MatchDetails from '../components/MatchDetails';
import ScoreBar from '../components/ScoreBar';
import SkillList from '../components/SkillList';
import { useAuth } from '../context/AuthContext';
import { useAsync } from '../hooks/useAsync';
import { usePageTitle } from '../hooks/usePageTitle';

export default function JobDetail() {
  const { id } = useParams();
  const { user } = useAuth();
  const { data, error, loading, reload } = useAsync((signal) => jobs.get(id, { signal }), [id]);
  usePageTitle(data?.job.title ?? 'Job');

  if (loading && !data) return <Loading label="Loading the job" />;
  if (error?.status === 404) {
    return (
      <div className="state">
        <h1>Job not found</h1>
        <p>It may have been closed or removed.</p>
        <Link to={user?.role === 'employer' ? '/employer/jobs' : '/jobs'}>Back to the list</Link>
      </div>
    );
  }
  if (error) return <ErrorState error={error} onRetry={reload} />;

  const { job, match, application } = data;
  return (
    <article className="prose wide">
      <p>
        <Link to={user?.role === 'employer' ? '/employer/jobs' : '/jobs'}>Back to jobs</Link>
      </p>
      <h1>{job.title}</h1>
      <p className="card-sub">
        {job.company} / {jobMeta(job)}
        {job.status === 'closed' && ' / Closed'}
      </p>
      {match && (
        <section className="panel" aria-label="Your match">
          <ScoreBar score={match.score} />
          <MatchDetails match={match} />
        </section>
      )}
      {user?.role === 'candidate' && (
        <ApplyPanel
          key={job.id}
          job={job}
          application={application}
          hasProfile={Boolean(match)}
          onChange={reload}
        />
      )}
      <h2>About the role</h2>
      <p className="description">{job.description}</p>
      <h2>Skills</h2>
      <SkillList
        label="Required skills"
        skills={job.required_skills}
        have={match?.matched_required ?? []}
      />
      {job.nice_skills.length > 0 && (
        <>
          <h3>Nice to have</h3>
          <SkillList
            label="Nice-to-have skills"
            skills={job.nice_skills}
            have={match?.matched_nice ?? []}
          />
        </>
      )}
    </article>
  );
}
