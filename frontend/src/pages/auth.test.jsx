import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { ApiError } from '../api/client';
import { employerUser, renderPage } from '../test/utils';
import Login from './Login';
import Register from './Register';

describe('Login', () => {
  it('shows plain validation messages and does not call the server', async () => {
    const { auth } = renderPage(<Login />);
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(screen.getByText('Enter your email address.')).toBeInTheDocument();
    expect(screen.getByText('Enter your password.')).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText('Email'), 'nope');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(screen.getByText('That does not look like an email address.')).toBeInTheDocument();
    expect(auth.signIn).not.toHaveBeenCalled();
  });

  it('signs in and sends the person to their home page', async () => {
    const signIn = vi.fn().mockResolvedValue(employerUser);
    renderPage(<Login />, { path: '/login', route: '/login', auth: { signIn } });
    await userEvent.type(screen.getByLabelText('Email'), 'boss@example.com');
    await userEvent.type(screen.getByLabelText('Password'), 'correct-horse-battery');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(signIn).toHaveBeenCalledWith('boss@example.com', 'correct-horse-battery');
    expect(await screen.findByText(/elsewhere/)).toBeInTheDocument();
  });

  it('shows the server message when the password is wrong', async () => {
    const signIn = vi
      .fn()
      .mockRejectedValue(new ApiError(401, 'unauthorized', 'Email or password is incorrect.'));
    renderPage(<Login />, { auth: { signIn } });
    await userEvent.type(screen.getByLabelText('Email'), 'a@example.com');
    await userEvent.type(screen.getByLabelText('Password'), 'x');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Email or password is incorrect.');
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeEnabled();
  });

  it('says how long to wait when rate limited', async () => {
    const signIn = vi
      .fn()
      .mockRejectedValue(new ApiError(429, 'rate_limited', 'Too many.', { retryAfter: 42 }));
    renderPage(<Login />, { auth: { signIn } });
    await userEvent.type(screen.getByLabelText('Email'), 'a@example.com');
    await userEvent.type(screen.getByLabelText('Password'), 'x');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Try again in 42 seconds.');
  });

  it('fills in the demo logins', async () => {
    renderPage(<Login />);
    await userEvent.click(screen.getByRole('button', { name: /fill in demo candidate/i }));
    expect(screen.getByLabelText('Email')).toHaveValue('demo.candidate@hireshelf.test');
  });

  it('tells people when their session ended', () => {
    renderPage(<Login />, { auth: { sessionEnded: true } });
    expect(screen.getByRole('status')).toHaveTextContent('Your session ended');
  });
});

describe('Register', () => {
  it('validates every field with specific messages', async () => {
    renderPage(<Register />);
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }));
    expect(screen.getByText('Enter your email address.')).toBeInTheDocument();
    expect(screen.getByText('Use at least 10 characters.')).toBeInTheDocument();
    expect(screen.getByText('Choose one.')).toBeInTheDocument();
  });

  it('registers a candidate and moves on to the profile form', async () => {
    const register = vi
      .fn()
      .mockResolvedValue({ id: 5, email: 'new@example.com', role: 'candidate' });
    renderPage(<Register />, { path: '/register', route: '/register', auth: { register } });
    await userEvent.click(screen.getByRole('radio', { name: 'Looking for work' }));
    await userEvent.type(screen.getByLabelText('Email'), 'new@example.com');
    await userEvent.type(screen.getByLabelText('Password'), 'a-long-enough-password');
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }));
    await waitFor(() =>
      expect(register).toHaveBeenCalledWith(
        'new@example.com',
        'a-long-enough-password',
        'candidate',
      ),
    );
  });

  it('shows a duplicate-email error from the server', async () => {
    const register = vi
      .fn()
      .mockRejectedValue(
        new ApiError(409, 'conflict', 'An account with this email already exists.'),
      );
    renderPage(<Register />, { auth: { register } });
    await userEvent.click(screen.getByRole('radio', { name: 'Hiring' }));
    await userEvent.type(screen.getByLabelText('Email'), 'dup@example.com');
    await userEvent.type(screen.getByLabelText('Password'), 'a-long-enough-password');
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('already exists');
  });
});
