import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import Field from '../components/Field';
import { Alert } from '../components/Feedback';
import { homeFor } from '../components/ProtectedRoute';
import { useAuth } from '../context/AuthContext';
import { usePageTitle } from '../hooks/usePageTitle';
import { describeAuthError } from './Login';

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
export const MIN_PASSWORD = 10;

export function validateRegistration({ email, password, role }) {
  const errors = {};
  if (!email.trim()) errors.email = 'Enter your email address.';
  else if (!EMAIL_PATTERN.test(email.trim()))
    errors.email = 'That does not look like an email address.';
  if (password.length < MIN_PASSWORD) errors.password = `Use at least ${MIN_PASSWORD} characters.`;
  else if (password.length > 128) errors.password = 'Use 128 characters or fewer.';
  if (!role) errors.role = 'Choose one.';
  return errors;
}

export default function Register() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ email: '', password: '', role: '' });
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState(null);
  const [busy, setBusy] = useState(false);
  usePageTitle('Create account');

  const set = (name) => (event) => setForm((f) => ({ ...f, [name]: event.target.value }));

  async function submit(event) {
    event.preventDefault();
    const found = validateRegistration(form);
    setErrors(found);
    setFormError(null);
    if (Object.keys(found).length) return;

    setBusy(true);
    try {
      const user = await register(form.email.trim(), form.password, form.role);
      navigate(user.role === 'candidate' ? '/profile' : homeFor(user), { replace: true });
    } catch (error) {
      setErrors(error.fieldErrors ?? {});
      setFormError(describeAuthError(error));
      setBusy(false);
    }
  }

  return (
    <div className="narrow">
      <h1>Create an account</h1>
      {formError && <Alert>{formError}</Alert>}
      <form onSubmit={submit} noValidate>
        <fieldset className={errors.role ? 'field-invalid' : undefined}>
          <legend>I am</legend>
          <label className="choice">
            <input
              type="radio"
              name="role"
              value="candidate"
              checked={form.role === 'candidate'}
              onChange={set('role')}
            />
            Looking for work
          </label>
          <label className="choice">
            <input
              type="radio"
              name="role"
              value="employer"
              checked={form.role === 'employer'}
              onChange={set('role')}
            />
            Hiring
          </label>
          {errors.role && <p className="field-error">{errors.role}</p>}
        </fieldset>
        <Field label="Email" error={errors.email}>
          {(props) => (
            <input
              {...props}
              type="email"
              autoComplete="email"
              value={form.email}
              onChange={set('email')}
            />
          )}
        </Field>
        <Field
          label="Password"
          hint={`At least ${MIN_PASSWORD} characters. A few random words works well.`}
          error={errors.password}
        >
          {(props) => (
            <input
              {...props}
              type="password"
              autoComplete="new-password"
              value={form.password}
              onChange={set('password')}
            />
          )}
        </Field>
        <button type="submit" className="button button-primary" disabled={busy}>
          {busy ? 'Creating account...' : 'Create account'}
        </button>
      </form>
      <p className="below-form">
        Already registered? <Link to="/login">Sign in</Link>.
      </p>
    </div>
  );
}
