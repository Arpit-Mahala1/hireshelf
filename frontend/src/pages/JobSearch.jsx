import { useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { candidates, jobs } from '../api/endpoints';
import Field from '../components/Field';
import { EmptyState, ErrorState, Loading } from '../components/Feedback';
import JobCard from '../components/JobCard';
import LocationPicker from '../components/LocationPicker';
import Pagination from '../components/Pagination';
import SkillPicker from '../components/SkillPicker';
import { useAsync } from '../hooks/useAsync';
import { usePageTitle } from '../hooks/usePageTitle';

const PAGE_SIZE = 10;

/** URL query -> the filter values shown in the form. The URL is the source of truth. */
export function readFilters(params) {
  return {
    skills: params.getAll('skills').map((name) => ({ name })),
    job_type: params.get('job_type') ?? '',
    locations: params.get('location_id')
      ? [
          {
            id: Number(params.get('location_id')),
            label: params.get('place') ?? 'Selected location',
          },
        ]
      : [],
    remote: params.get('remote') === 'true',
    experience: params.get('experience') ?? '',
  };
}

export function toQuery(filters) {
  const query = new URLSearchParams();
  filters.skills.forEach((s) => query.append('skills', s.name));
  if (filters.job_type) query.set('job_type', filters.job_type);
  if (filters.locations[0]) {
    query.set('location_id', String(filters.locations[0].id));
    query.set('place', filters.locations[0].label);
  }
  if (filters.remote) query.set('remote', 'true');
  if (filters.experience !== '') query.set('experience', filters.experience);
  return query;
}

function Filters({ initial, profileSkillCount, onApply }) {
  const [draft, setDraft] = useState(initial);
  const [error, setError] = useState(null);

  function submit(event) {
    event.preventDefault();
    const years = draft.experience;
    if (years !== '' && (Number.isNaN(Number(years)) || Number(years) < 0 || Number(years) > 60)) {
      setError('Enter a number from 0 to 60.');
      return;
    }
    setError(null);
    onApply(draft);
  }

  return (
    <form className="filters" onSubmit={submit} noValidate aria-label="Search filters">
      <SkillPicker
        label="Skills to search with"
        hint={`Leave empty to use the ${profileSkillCount} skills on your profile.`}
        selected={draft.skills}
        max={20}
        onChange={(skills) => setDraft((d) => ({ ...d, skills }))}
      />
      <div className="filter-row">
        <Field label="Type">
          {(props) => (
            <select
              {...props}
              value={draft.job_type}
              onChange={(e) => setDraft((d) => ({ ...d, job_type: e.target.value }))}
            >
              <option value="">Jobs and internships</option>
              <option value="job">Jobs only</option>
              <option value="internship">Internships only</option>
            </select>
          )}
        </Field>
        <Field
          label="Experience on offer"
          hint="Only roles that accept this many years."
          error={error}
        >
          {(props) => (
            <input
              {...props}
              type="number"
              min="0"
              max="60"
              step="0.5"
              value={draft.experience}
              onChange={(e) => setDraft((d) => ({ ...d, experience: e.target.value }))}
            />
          )}
        </Field>
      </div>
      <LocationPicker
        label="Location"
        selected={draft.locations}
        max={1}
        onChange={(locations) => setDraft((d) => ({ ...d, locations }))}
      />
      <label className="choice">
        <input
          type="checkbox"
          checked={draft.remote}
          onChange={(e) => setDraft((d) => ({ ...d, remote: e.target.checked }))}
        />
        Remote jobs only
      </label>
      <button type="submit" className="button button-primary">
        Search
      </button>
    </form>
  );
}

function Results({ params, page, onPage }) {
  const { data, error, loading, reload } = useAsync(
    (signal) => jobs.search({ ...paramsToObject(params), page, page_size: PAGE_SIZE }, { signal }),
    [params.toString(), page],
  );

  if (loading && !data) return <Loading label="Finding matches" />;
  if (error) return <ErrorState error={error} onRetry={reload} />;
  if (data.total === 0) {
    return (
      <EmptyState title="No matching jobs">
        Nothing open shares a required skill with this search. Try removing a filter or adding more
        skills.
      </EmptyState>
    );
  }
  return (
    <section aria-labelledby="results-title" aria-busy={loading}>
      <h2 id="results-title" className="results-title">
        {data.truncated
          ? `The best ${data.total.toLocaleString()} matches`
          : `${data.total.toLocaleString()} matching ${data.total === 1 ? 'job' : 'jobs'}`}
      </h2>
      <p className="hint">
        Skills you have are shaded. Open &quot;Why this score&quot; to see the breakdown.
      </p>
      <ul className="cards">
        {data.items.map(({ job, match }) => (
          <JobCard key={job.id} job={job} match={match} />
        ))}
      </ul>
      <Pagination
        page={data.page}
        totalPages={data.total_pages}
        total={data.total}
        onChange={onPage}
      />
    </section>
  );
}

function paramsToObject(params) {
  const result = {};
  for (const key of new Set(params.keys())) {
    if (key === 'place' || key === 'page') continue;
    const values = params.getAll(key);
    result[key] = values.length > 1 || key === 'skills' ? values : values[0];
  }
  return result;
}

export default function JobSearch() {
  usePageTitle('Find jobs');
  const [params, setParams] = useSearchParams();
  const profile = useAsync((signal) => candidates.getProfile({ signal }), []);
  const filters = useMemo(() => readFilters(params), [params]);
  const page = Number(params.get('page')) || 1;

  function apply(next) {
    setParams(toQuery(next));
  }

  function changePage(next) {
    const query = new URLSearchParams(params);
    query.set('page', String(next));
    setParams(query);
    window.scrollTo?.(0, 0);
  }

  if (profile.loading && !profile.data && !profile.error)
    return <Loading label="Loading your profile" />;
  if (profile.error?.code === 'profile_required') {
    return (
      <EmptyState
        title="Create your profile first"
        action={{ to: '/profile', label: 'Create profile' }}
      >
        Matching needs your skills and experience. It takes a couple of minutes.
      </EmptyState>
    );
  }
  if (profile.error) return <ErrorState error={profile.error} onRetry={profile.reload} />;

  return (
    <>
      <h1>Find jobs</h1>
      <p>
        Results are ranked for you using your profile. <Link to="/profile">Edit your profile</Link>
      </p>
      <Filters
        key={params.toString().replace(/&?page=\d+/, '')}
        initial={filters}
        profileSkillCount={profile.data.skills.length}
        onApply={apply}
      />
      <Results params={params} page={page} onPage={changePage} />
    </>
  );
}
