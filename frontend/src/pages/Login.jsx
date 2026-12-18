import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import Field from '../components/Field';
import { Alert } from '../components/Feedback';
import { homeFor } from '../components/ProtectedRoute';
import { useAuth } from '../context/AuthContext';
import { usePageTitle } from '../hooks/usePageTitle';

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export const DEMO_ACCOUNTS = [
  {
    label: 'Demo candidate',
    email: 'demo.candidate@hireshelf.test',
    password: 'demo-candidate-2026',
  },
  { label: 'Demo employer', email: 'demo.employer@hireshelf.test', password: 'demo-employer-2026' },
];

export function validateLogin({ email, password }) {
  const errors = {};
  if (!email.trim()) errors.email = 'Enter your email address.';
  else if (!EMAIL_PATTERN.test(email.trim()))
    errors.email = 'That does not look like an email address.';
  if (!password) errors.password = 'Enter your password.';
  return errors;
}

export function describeAuthError(error) {
  if (error.status === 429) {
    const wait = error.retryAfter ? ` Try again in ${error.retryAfter} seconds.` : '';
    return `Too many attempts.${wait}`;
  }
  return error.message;
}

export default function Login() {
  const { signIn, sessionEnded } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [form, setForm] = useState({ email: '', password: '' });
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState(null);
  const [busy, setBusy] = useState(false);
  usePageTitle('Sign in');

  const set = (name) => (event) => setForm((f) => ({ ...f, [name]: event.target.value }));

  async function submit(event) {
    event.preventDefault();
    const found = validateLogin(form);
    setErrors(found);
    setFormError(null);
    if (Object.keys(found).length) return;

    setBusy(true);
    try {
      const user = await signIn(form.email.trim(), form.password);
      navigate(location.state?.from ?? homeFor(user), { replace: true });
    } catch (error) {
      setFormError(describeAuthError(error));
      setBusy(false);
    }
  }

  return (
    <div className="narrow">
      <h1>Sign in</h1>
      {sessionEnded && !formError && (
        <Alert kind="info">Your session ended. Please sign in again.</Alert>
      )}
      {formError && <Alert>{formError}</Alert>}
      <form onSubmit={submit} noValidate>
        <Field label="Email" error={errors.email}>
          {(props) => (
            <input
              {...props}
              type="email"
              autoComplete="username"
              value={form.email}
              onChange={set('email')}
            />
          )}
        </Field>
        <Field label="Password" error={errors.password}>
          {(props) => (
            <input
              {...props}
              type="password"
              autoComplete="current-password"
              value={form.password}
              onChange={set('password')}
            />
          )}
        </Field>
        <button type="submit" className="button button-primary" disabled={busy}>
          {busy ? 'Signing in...' : 'Sign in'}
        </button>
      </form>
      <p className="below-form">
        No account yet? <Link to="/register">Create one</Link>.
      </p>

      <section className="demo" aria-labelledby="demo-title">
        <h2 id="demo-title">Demo accounts</h2>
        <p>
          Reviewing this project? Use one of these. Anything you register on the live site is
          deleted when the server restarts.
        </p>
        <ul className="demo-list">
          {DEMO_ACCOUNTS.map((account) => (
            <li key={account.email}>
              <button
                type="button"
                className="button"
                onClick={() => setForm({ email: account.email, password: account.password })}
              >
                Fill in {account.label.toLowerCase()}
              </button>
              <span className="hint"> {account.email}</span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
