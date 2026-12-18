import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { jobs } from '../api/endpoints';
import Field from '../components/Field';
import { Alert, ErrorState, Loading } from '../components/Feedback';
import LocationPicker from '../components/LocationPicker';
import SkillPicker from '../components/SkillPicker';
import { useAsync } from '../hooks/useAsync';
import { usePageTitle } from '../hooks/usePageTitle';

const EMPTY = {
  title: '',
  company: '',
  description: '',
  required: [],
  nice: [],
  min_exp: '0',
  max_exp: '2',
  job_type: 'job',
  is_remote: false,
  locations: [],
};

export function validateJob(form) {
  const errors = {};
  const title = form.title.trim();
  if (title.length < 3) errors.title = 'Enter a job title of at least 3 characters.';
  else if (title.length > 120) errors.title = 'Use 120 characters or fewer.';
  const company = form.company.trim();
  if (company.length < 2) errors.company = 'Enter the company name.';
  else if (company.length > 120) errors.company = 'Use 120 characters or fewer.';
  const description = form.description.trim();
  if (description.length < 20) errors.description = 'Describe the role in at least 20 characters.';
  else if (description.length > 8000) errors.description = 'Use 8,000 characters or fewer.';
  if (form.required.length === 0) errors.required_skills = 'Add at least one required skill.';
  const min = Number(form.min_exp);
  const max = Number(form.max_exp);
  const whole = (value) => Number.isInteger(value) && value >= 0 && value <= 60;
  if (form.min_exp === '' || !whole(min)) errors.min_exp = 'Enter a whole number from 0 to 60.';
  if (form.max_exp === '' || !whole(max)) errors.max_exp = 'Enter a whole number from 0 to 60.';
  else if (whole(min) && max < min)
    errors.max_exp = 'The maximum cannot be lower than the minimum.';
  if (!form.is_remote && form.locations.length === 0)
    errors.location_id = 'Choose a location, or mark the job as remote.';
  return errors;
}

export function toPayload(form) {
  return {
    title: form.title.trim(),
    company: form.company.trim(),
    description: form.description.trim(),
    required_skills: form.required.map((s) => s.name),
    nice_skills: form.nice.map((s) => s.name),
    min_exp: Number(form.min_exp),
    max_exp: Number(form.max_exp),
    job_type: form.job_type,
    is_remote: form.is_remote,
    location_id: form.locations[0]?.id ?? null,
  };
}

function fromJob(job) {
  return {
    title: job.title,
    company: job.company,
    description: job.description,
    required: job.required_skills.map((s) => ({ name: s.name })),
    nice: job.nice_skills.map((s) => ({ name: s.name })),
    min_exp: String(job.min_exp),
    max_exp: String(job.max_exp),
    job_type: job.job_type,
    is_remote: job.is_remote,
    locations: job.location ? [job.location] : [],
  };
}

function JobFormBody({ id, initial }) {
  const editing = Boolean(id);
  const navigate = useNavigate();
  const [form, setForm] = useState(initial);
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState(null);
  const [busy, setBusy] = useState(false);

  const set = (name) => (event) => setForm((f) => ({ ...f, [name]: event.target.value }));

  async function submit(event) {
    event.preventDefault();
    const found = validateJob(form);
    setErrors(found);
    setFormError(null);
    if (Object.keys(found).length) return;

    setBusy(true);
    try {
      const payload = toPayload(form);
      if (editing) await jobs.update(id, payload);
      else await jobs.create(payload);
      navigate('/employer/jobs');
    } catch (failure) {
      setErrors(failure.fieldErrors ?? {});
      setFormError(failure.message);
      setBusy(false);
    }
  }

  return (
    <div className="narrow wide-form">
      <h1>{editing ? 'Edit job' : 'Post a job'}</h1>
      {formError && <Alert>{formError}</Alert>}
      <form onSubmit={submit} noValidate>
        <Field label="Job title" error={errors.title}>
          {(props) => <input {...props} type="text" value={form.title} onChange={set('title')} />}
        </Field>
        <Field label="Company" error={errors.company}>
          {(props) => (
            <input
              {...props}
              type="text"
              autoComplete="organization"
              value={form.company}
              onChange={set('company')}
            />
          )}
        </Field>
        <Field
          label="Description"
          hint={`${form.description.trim().length} of 8,000 characters. Plain text only.`}
          error={errors.description}
        >
          {(props) => (
            <textarea {...props} rows={8} value={form.description} onChange={set('description')} />
          )}
        </Field>
        <SkillPicker
          label="Required skills"
          hint="Candidates are scored mostly on these."
          selected={form.required}
          exclude={form.nice.map((s) => s.name)}
          max={30}
          onChange={(required) => setForm((f) => ({ ...f, required }))}
          error={errors.required_skills}
        />
        <SkillPicker
          label="Nice-to-have skills"
          hint="Optional. These add a smaller number of points."
          selected={form.nice}
          exclude={form.required.map((s) => s.name)}
          max={30}
          onChange={(nice) => setForm((f) => ({ ...f, nice }))}
          error={errors.nice_skills}
        />
        <div className="filter-row">
          <Field label="Minimum years of experience" error={errors.min_exp}>
            {(props) => (
              <input
                {...props}
                type="number"
                min="0"
                max="60"
                step="1"
                value={form.min_exp}
                onChange={set('min_exp')}
              />
            )}
          </Field>
          <Field label="Maximum years of experience" error={errors.max_exp}>
            {(props) => (
              <input
                {...props}
                type="number"
                min="0"
                max="60"
                step="1"
                value={form.max_exp}
                onChange={set('max_exp')}
              />
            )}
          </Field>
        </div>
        <Field label="Type" error={errors.job_type}>
          {(props) => (
            <select {...props} value={form.job_type} onChange={set('job_type')}>
              <option value="job">Job</option>
              <option value="internship">Internship</option>
            </select>
          )}
        </Field>
        <label className="choice">
          <input
            type="checkbox"
            checked={form.is_remote}
            onChange={(e) => setForm((f) => ({ ...f, is_remote: e.target.checked }))}
          />
          This job is remote
        </label>
        <LocationPicker
          label={form.is_remote ? 'Location (optional for remote jobs)' : 'Location'}
          selected={form.locations}
          max={1}
          onChange={(locations) => setForm((f) => ({ ...f, locations }))}
          error={errors.location_id}
        />
        <div className="actions">
          <button type="submit" className="button button-primary" disabled={busy}>
            {busy ? 'Saving...' : editing ? 'Save changes' : 'Post job'}
          </button>
          <Link className="button" to="/employer/jobs">
            Cancel
          </Link>
        </div>
      </form>
    </div>
  );
}

export default function JobForm() {
  const { id } = useParams();
  usePageTitle(id ? 'Edit job' : 'Post a job');
  const existing = useAsync(
    (signal) => (id ? jobs.get(id, { signal }) : Promise.resolve(null)),
    [id],
  );

  if (existing.loading && !existing.data && id) return <Loading label="Loading the job" />;
  if (existing.error) return <ErrorState error={existing.error} onRetry={existing.reload} />;
  const initial = existing.data?.job ? fromJob(existing.data.job) : EMPTY;
  return <JobFormBody key={id ?? 'new'} id={id} initial={initial} />;
}
