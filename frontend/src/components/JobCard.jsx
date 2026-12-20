import { Link } from 'react-router-dom';
import MatchDetails from './MatchDetails';
import ScoreBar from './ScoreBar';
import SkillList from './SkillList';

export const JOB_TYPE_LABEL = { job: 'Full-time job', internship: 'Internship' };

export function jobMeta(job) {
  const place = job.is_remote ? 'Remote' : (job.location?.label ?? 'Location not set');
  return [place, JOB_TYPE_LABEL[job.job_type], `${job.min_exp}-${job.max_exp} years`].join(' / ');
}

export default function JobCard({ job, match }) {
  return (
    <li className="card">
      <div className="card-head">
        <div>
          <h2 className="card-title">
            <Link to={`/jobs/${job.id}`}>{job.title}</Link>
          </h2>
          <p className="card-sub">
            {job.company} / {jobMeta(job)}
          </p>
        </div>
        <ScoreBar score={match.score} />
      </div>
      <SkillList
        label="Required skills"
        skills={job.required_skills}
        have={match.matched_required}
      />
      <MatchDetails match={match} />
      <p className="card-extra">
        <Link className="button" to={`/jobs/${job.id}`}>
          View and apply
        </Link>
      </p>
    </li>
  );
}
