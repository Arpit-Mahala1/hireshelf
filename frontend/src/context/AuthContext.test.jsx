import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthProvider, useAuth } from './AuthContext';

vi.mock('../api/endpoints', () => ({
  auth: { login: vi.fn(), register: vi.fn(), logout: vi.fn(), me: vi.fn() },
}));
import { auth } from '../api/endpoints';

function Probe() {
  const { user, restoring, signIn, signOut } = useAuth();
  if (restoring) return <p>restoring</p>;
  return (
    <div>
      <p>{user ? `signed in as ${user.email}` : 'signed out'}</p>
      <button onClick={() => signIn('a@example.com', 'pw')}>in</button>
      <button onClick={signOut}>out</button>
    </div>
  );
}

const renderProbe = () =>
  render(
    <AuthProvider>
      <Probe />
    </AuthProvider>,
  );

describe('AuthProvider', () => {
  beforeEach(() => vi.clearAllMocks());

  it('starts signed out when there is no saved token', () => {
    renderProbe();
    expect(screen.getByText('signed out')).toBeInTheDocument();
    expect(auth.me).not.toHaveBeenCalled();
  });

  it('stores the token in sessionStorage only, never localStorage', async () => {
    auth.login.mockResolvedValue({
      access_token: 'tok',
      user: { id: 1, email: 'a@example.com', role: 'candidate' },
    });
    renderProbe();
    await userEvent.click(screen.getByText('in'));
    expect(await screen.findByText('signed in as a@example.com')).toBeInTheDocument();
    expect(window.sessionStorage.getItem('hireshelf.token')).toBe('tok');
    expect(window.localStorage.length).toBe(0);
  });

  it('restores a saved session by asking the server who the user is', async () => {
    window.sessionStorage.setItem('hireshelf.token', 'saved');
    auth.me.mockResolvedValue({ id: 3, email: 'back@example.com', role: 'employer' });
    renderProbe();
    expect(screen.getByText('restoring')).toBeInTheDocument();
    expect(await screen.findByText('signed in as back@example.com')).toBeInTheDocument();
  });

  it('drops a saved token the server no longer accepts', async () => {
    window.sessionStorage.setItem('hireshelf.token', 'stale');
    auth.me.mockRejectedValue(new Error('401'));
    renderProbe();
    expect(await screen.findByText('signed out')).toBeInTheDocument();
    expect(window.sessionStorage.getItem('hireshelf.token')).toBeNull();
  });

  it('signs out locally even if the server call fails', async () => {
    window.sessionStorage.setItem('hireshelf.token', 'saved');
    auth.me.mockResolvedValue({ id: 3, email: 'back@example.com', role: 'employer' });
    auth.logout.mockRejectedValue(new Error('offline'));
    renderProbe();
    await screen.findByText('signed in as back@example.com');
    await userEvent.click(screen.getByText('out'));
    await waitFor(() => expect(screen.getByText('signed out')).toBeInTheDocument());
    expect(window.sessionStorage.getItem('hireshelf.token')).toBeNull();
  });
});
