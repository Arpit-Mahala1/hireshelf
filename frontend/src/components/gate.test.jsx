import { act, render, screen } from '@testing-library/react';
import { Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { candidateUser, employerUser, renderPage } from '../test/utils';
import ProtectedRoute from './ProtectedRoute';
import ServerGate from './ServerGate';

describe('ServerGate', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.stubGlobal('fetch', vi.fn());
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it('shows the wake-up message while the server is down, retries, then shows the app', async () => {
    fetch.mockRejectedValue(new TypeError('offline'));
    render(
      <ServerGate>
        <p>the app</p>
      </ServerGate>,
    );
    expect(screen.getByText('Connecting...')).toBeInTheDocument();

    await act(() => vi.advanceTimersByTimeAsync(3000));
    expect(screen.getByText(/server is waking up/i)).toBeInTheDocument();
    expect(screen.queryByText('the app')).not.toBeInTheDocument();

    await act(() => vi.advanceTimersByTimeAsync(3000));
    expect(fetch.mock.calls.length).toBeGreaterThanOrEqual(3); // it keeps polling

    fetch.mockResolvedValue(new Response('{"status":"ok"}', { status: 200 }));
    await act(() => vi.advanceTimersByTimeAsync(3500));
    expect(screen.getByText('the app')).toBeInTheDocument();
    expect(fetch.mock.calls[0][0]).toMatch(/\/health$/);
  });

  it('shows the app straight away when the server answers quickly', async () => {
    fetch.mockResolvedValue(new Response('{"status":"ok"}', { status: 200 }));
    render(
      <ServerGate>
        <p>the app</p>
      </ServerGate>,
    );
    await act(() => vi.advanceTimersByTimeAsync(10));
    expect(screen.getByText('the app')).toBeInTheDocument();
  });
});

function guarded(user, requiredRole, restoring = false) {
  return renderPage(
    <Routes>
      <Route element={<ProtectedRoute requiredRole={requiredRole} />}>
        <Route path="/secret" element={<p>secret page</p>} />
      </Route>
      <Route path="/login" element={<p>login page</p>} />
      <Route path="/jobs" element={<p>candidate home</p>} />
      <Route path="/employer/jobs" element={<p>employer home</p>} />
    </Routes>,
    { route: '/secret', user, auth: { restoring } },
  );
}

describe('ProtectedRoute', () => {
  it('sends signed-out visitors to the login page', () => {
    guarded(null);
    expect(screen.getByText('login page')).toBeInTheDocument();
  });

  it('waits while the saved session is being checked', () => {
    guarded(null, undefined, true);
    expect(screen.getByRole('status')).toHaveTextContent('Checking your session');
  });

  it('lets the right role through', () => {
    guarded(candidateUser, 'candidate');
    expect(screen.getByText('secret page')).toBeInTheDocument();
  });

  it('moves the wrong role to its own home page', () => {
    guarded(employerUser, 'candidate');
    expect(screen.getByText('employer home')).toBeInTheDocument();
  });
});
