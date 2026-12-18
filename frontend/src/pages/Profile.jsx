import { useState } from 'react';
import { Link } from 'react-router-dom';
import { candidates } from '../api/endpoints';
import ConfirmButton from '../components/ConfirmButton';
import Field from '../components/Field';
import { Alert, ErrorState, Loading } from '../components/Feedback';
import LocationPicker from '../components/LocationPicker';
import SkillPicker from '../components/SkillPicker';
import { useAsync } from '../hooks/useAsync';
import { usePageTitle } from '../hooks/usePageTitle';

const EMPTY = {
  full_name: '',
  total_experience_years: '',
  job_type_pref: 'job',
  skills: [],
  locations: [],
};

export function validateProfile(form) {
  const errors = {};
  const name = form.full_name.trim();
  if (name.length < 2) errors.full_name = 'Enter your full name.';
  else if (name.length > 100) errors.full_name = 'Use 100 characters or fewer.';
  else if (!/^\p{L}[\p{L} .'-]*$/u.test(name))
    errors.full_name = 'Use letters, spaces, apostrophes, periods and hyphens only.';

  const years = form.total_experience_years;
  if (years === '' || Number.isNaN(Number(years)))
    errors.total_experience_years =
      'Enter your years of experience. Use 0 if you are starting out.';
  else if (Number(years) < 0 || Number(years) > 60)
    errors.total_experience_years = 'Enter a number from 0 to 60.';

  if (form.skills.length === 0)
    errors.skills = 'Add at least one skill so we can match you to jobs.';
  const badYears = form.skills.find(
    (s) => s.years !== '' && s.years != null && (Number(s.years) < 0 || Number(s.years) > 60),
  );
  if (badYears) errors.skills = `Years for ${badYears.name} must be between 0 and 60.`;
  return errors;
}

export function toPayload(form) {
  return {
    full_name: form.full_name.trim(),
    total_experience_years: Number(form.total_experience_years),
    job_type_pref: form.job_type_pref,
    skills: form.skills.map((s) => ({
      name: s.name,
      ...(s.years !== '' && s.years != null ? { years: Number(s.years) } : {}),
    })),
    location_ids: form.locations.map((l) => l.id),
  };
}

function fromProfile(profile) {
  return {
    full_name: profile.full_name,
    total_experience_years: String(profile.total_experience_years),
    job_type_pref: profile.job_type_pref,
    skills: profile.skills.map((s) => ({ name: s.name, years: s.years ?? '' })),
    locations: profile.locations,
  };
}

function ProfileForm({ profile, onChanged }) {
  const [form, setForm] = useState(() => (profile ? fromProfile(profile) : EMPTY));
  const [errors, setErrors] = useState({});
  const [status, setStatus] = useState(null);
  const [busy, setBusy] = useState(false);

  const hasProfile = Boolean(profile);
  const set = (name) => (event) => setForm((f) => ({ ...f, [name]: event.target.value }));

  async function submit(event) {
    event.preventDefault();
    const found = validateProfile(form);
    setErrors(found);
    setStatus(null);
    if (Object.keys(found).length) return;

    setBusy(true);
    try {
      await candidates.saveProfile(toPayload(form));
      setStatus({ kind: 'success', text: 'Profile saved.' });
      onChanged();
    } catch (failure) {
      setErrors(failure.fieldErrors ?? {});
      setStatus({ kind: 'error', text: failure.message });
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    try {
      await candidates.deleteProfile();
      onChanged();
    } catch (failure) {
      setStatus({ kind: 'error', text: failure.message });
      setBusy(false);
    }
  }

  return (
    <div className="narrow">
      <h1>{hasProfile ? 'Your profile' : 'Create your profile'}</h1>
      {!hasProfile && (
        <p>Employers see your name, skills and experience, never your email address.</p>
      )}
      {status && (
        <Alert kind={status.kind === 'success' ? 'success' : 'error'}>{status.text}</Alert>
      )}
      {status?.kind === 'success' && (
        <p>
          <Link to="/jobs">See jobs that match you</Link>
        </p>
      )}
      <form onSubmit={submit} noValidate>
        <Field label="Full name" error={errors.full_name}>
          {(props) => (
            <input
              {...props}
              type="text"
              autoComplete="name"
              value={form.full_name}
              onChange={set('full_name')}
            />
          )}
        </Field>
        <Field
          label="Total years of experience"
          hint="Include internships and part-time work."
          error={errors.total_experience_years}
        >
          {(props) => (
            <input
              {...props}
              type="number"
              min="0"
              max="60"
              step="0.5"
              value={form.total_experience_years}
              onChange={set('total_experience_years')}
            />
          )}
        </Field>
        <Field label="I am looking for" error={errors.job_type_pref}>
          {(props) => (
            <select {...props} value={form.job_type_pref} onChange={set('job_type_pref')}>
              <option value="job">A job</option>
              <option value="internship">An internship</option>
              <option value="either">Either</option>
            </select>
          )}
        </Field>
        <SkillPicker
          label="Skills"
          hint="Years per skill are optional."
          withYears
          selected={form.skills}
          onChange={(skills) => setForm((f) => ({ ...f, skills }))}
          error={errors.skills}
        />
        <LocationPicker
          label="Preferred locations"
          hint="Up to 10. Leave empty if you have no preference."
          selected={form.locations}
          onChange={(locations) => setForm((f) => ({ ...f, locations }))}
          error={errors.location_ids}
        />
        <div className="actions">
          <button type="submit" className="button button-primary" disabled={busy}>
            {busy ? 'Saving...' : 'Save profile'}
          </button>
          {hasProfile && (
            <ConfirmButton
              label="Delete profile"
              question="Delete your profile and skills?"
              confirmLabel="Yes, delete"
              busy={busy}
              onConfirm={remove}
            />
          )}
        </div>
      </form>
    </div>
  );
}

export default function Profile() {
  usePageTitle('My profile');
  const { data, error, loading, reload } = useAsync(
    (signal) =>
      candidates.getProfile({ signal }).catch((failure) => {
        if (failure.code === 'profile_required') return { missing: true };
        throw failure;
      }),
    [],
  );

  if (loading && !data) return <Loading label="Loading your profile" />;
  if (error) return <ErrorState error={error} onRetry={reload} />;
  const profile = data.missing ? null : data;
  // The key rebuilds the form from fresh server data after a save or delete.
  return <ProfileForm key={profile?.updated_at ?? 'new'} profile={profile} onChanged={reload} />;
}
