import MatchDetails from './MatchDetails';
import ScoreBar from './ScoreBar';
import SkillList from './SkillList';

const PREFERENCE = {
  job: 'Looking for a job',
  internship: 'Looking for an internship',
  either: 'Open to a job or internship',
};

const yearsLabel = (n) => `${n} ${n === 1 ? 'year' : 'years'} of experience`;

export default function CandidateCard({ candidate, match, children }) {
  const places = candidate.locations.map((l) => l.label).join(', ');
  return (
    <li className="card">
      <div className="card-head">
        <div>
          <h2 className="card-title">{candidate.full_name}</h2>
          <p className="card-sub">
            {yearsLabel(candidate.total_experience_years)} / {PREFERENCE[candidate.job_type_pref]}
            {places && ` / ${places}`}
          </p>
        </div>
        <ScoreBar score={match.score} />
      </div>
      <SkillList label="Skills" skills={candidate.skills} have={match.matched_required} />
      <MatchDetails match={match} />
      {children && <div className="card-extra">{children}</div>}
    </li>
  );
}
