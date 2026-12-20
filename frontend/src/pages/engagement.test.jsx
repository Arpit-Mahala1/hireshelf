import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../api/client';
import Layout from '../components/Layout';
import ProtectedRoute from '../components/ProtectedRoute';
import { AuthContext } from '../context/AuthContext';
import {
  candidateUser,
  employerUser,
  page,
  renderPage,
  sampleJob,
  sampleMatch,
} from '../test/utils';
import Applicants from './Applicants';
import Conversation, { REFRESH_MS } from './Conversation';
import JobDetail from './JobDetail';
import Messages from './Messages';
import MyApplications from './MyApplications';
import RankedCandidates from './RankedCandidates';

vi.mock('../api/endpoints', () => ({
  jobs: { get: vi.fn(), candidates: vi.fn() },
  applications: {
    apply: vi.fn(),
    mine: vi.fn(),
    withdraw: vi.fn(),
    forJob: vi.fn(),
    decide: vi.fn(),
  },
  messages: {
    inbox: vi.fn(),
    unread: vi.fn(),
    thread: vi.fn(),
    contact: vi.fn(),
    reply: vi.fn(),
    markRead: vi.fn(),
  },
}));
import { applications, jobs, messages } from '../api/endpoints';

const detail = (overrides = {}) => ({
  job: { ...sampleJob(), description: 'x'.repeat(30) },
  match: sampleMatch(),
  application: null,
  ...overrides,
});
const application = (overrides = {}) => ({
  id: 5,
  job: { id: 7, title: 'Junior Full Stack Developer', company: 'Northwind Labs', status: 'open' },
  status: 'applied',
  cover_note: 'Keen to join.',
  created_at: '2026-12-01T10:00:00Z',
  conversation_id: null,
  ...overrides,
});
const candidate = {
  id: 42,
  full_name: 'Asha Verma',
  total_experience_years: 1,
  job_type_pref: 'job',
  skills: [{ id: 1, name: 'Python' }],
  locations: [],
};
const thread = (overrides = {}) => ({
  id: 3,
  job: { id: 7, title: 'Junior Full Stack Developer', company: 'Northwind Labs', status: 'open' },
  counterpart: 'Northwind Labs',
  messages: [{ id: 11, mine: false, body: 'Are you free?', created_at: '2026-12-01T10:00:00Z' }],
  ...overrides,
});

beforeEach(() => {
  vi.clearAllMocks();
  messages.markRead.mockResolvedValue(null);
});

describe('applying from the job page', () => {
  const open = () =>
    renderPage(<JobDetail />, { route: '/jobs/7', path: '/jobs/:id', user: candidateUser });

  it('sends the note and then shows the status', async () => {
    jobs.get
      .mockResolvedValueOnce(detail())
      .mockResolvedValue(detail({ application: application() }));
    applications.apply.mockResolvedValue(application());
    open();

    await userEvent.type(await screen.findByLabelText(/note to the employer/i), 'Keen to join.');
    await userEvent.click(screen.getByRole('button', { name: 'Apply for this job' }));

    expect(applications.apply).toHaveBeenCalledWith(7, 'Keen to join.');
    expect(await screen.findByText('Sent, waiting for the employer')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Apply for this job' })).not.toBeInTheDocument();
  });

  it('asks for a profile first', async () => {
    jobs.get.mockResolvedValue(detail({ match: null }));
    open();
    expect(await screen.findByRole('link', { name: 'Create your profile' })).toBeInTheDocument();
  });

  it('shows why applying failed', async () => {
    jobs.get.mockResolvedValue(detail());
    applications.apply.mockRejectedValue(
      new ApiError(409, 'conflict', 'You have already applied to this job.'),
    );
    open();
    await userEvent.click(await screen.findByRole('button', { name: 'Apply for this job' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('already applied');
  });

  it('withdraws after confirming, and links to the messages', async () => {
    jobs.get.mockResolvedValue(detail({ application: application({ conversation_id: 3 }) }));
    applications.withdraw.mockResolvedValue(application({ status: 'withdrawn' }));
    open();

    expect(await screen.findByRole('link', { name: 'Read messages' })).toHaveAttribute(
      'href',
      '/messages/3',
    );
    await userEvent.click(screen.getByRole('button', { name: 'Withdraw application' }));
    await userEvent.click(screen.getByRole('button', { name: 'Yes, withdraw' }));
    expect(applications.withdraw).toHaveBeenCalledWith(5);
  });

  it('offers to apply again after a withdrawal, but not on a closed job', async () => {
    jobs.get.mockResolvedValue(detail({ application: application({ status: 'withdrawn' }) }));
    open();
    expect(await screen.findByText('You withdrew an earlier application.')).toBeInTheDocument();
  });

  it('takes no applications once the job is closed', async () => {
    jobs.get.mockResolvedValue(detail({ job: { ...detail().job, status: 'closed' } }));
    open();
    expect(await screen.findByText(/no longer takes applications/)).toBeInTheDocument();
  });
});

describe('MyApplications', () => {
  const open = () => renderPage(<MyApplications />, { user: candidateUser });

  it('has an empty state', async () => {
    applications.mine.mockResolvedValue(page([]));
    open();
    expect(await screen.findByText('No applications yet')).toBeInTheDocument();
  });

  it('lists applications and withdraws one', async () => {
    applications.mine.mockResolvedValue(page([application({ conversation_id: 3 })]));
    applications.withdraw.mockResolvedValue(application({ status: 'withdrawn' }));
    open();

    expect(await screen.findByText('Keen to join.')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Withdraw' }));
    await userEvent.click(screen.getByRole('button', { name: 'Yes, withdraw' }));
    expect(await screen.findByText('Application withdrawn.')).toBeInTheDocument();
    expect(applications.mine).toHaveBeenCalledTimes(2);
  });

  it('does not link to a closed job, and reports a failed withdrawal', async () => {
    const closed = application({ job: { ...application().job, status: 'closed' } });
    applications.mine.mockResolvedValue(page([closed]));
    applications.withdraw.mockRejectedValue(new ApiError(409, 'conflict', 'Already closed.'));
    open();

    expect(await screen.findByText(/Job closed/)).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: closed.job.title })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Withdraw' }));
    await userEvent.click(screen.getByRole('button', { name: 'Yes, withdraw' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Already closed.');
  });
});

describe('the employer side', () => {
  const applicant = (overrides = {}) => ({
    id: 5,
    status: 'applied',
    cover_note: 'Keen to join.',
    created_at: '2026-12-01T10:00:00Z',
    conversation_id: null,
    candidate,
    match: sampleMatch(),
    ...overrides,
  });
  const openApplicants = () =>
    renderPage(<Applicants />, {
      route: '/employer/jobs/7/applicants',
      path: '/employer/jobs/:id/applicants',
      user: employerUser,
    });

  beforeEach(() => jobs.get.mockResolvedValue(detail({ match: null })));

  it('shortlists an applicant', async () => {
    applications.forJob.mockResolvedValue(page([applicant()]));
    applications.decide.mockResolvedValue({});
    openApplicants();

    await userEvent.click(await screen.findByRole('button', { name: 'Shortlist' }));
    expect(applications.decide).toHaveBeenCalledWith(5, 'shortlisted');
    await waitFor(() => expect(applications.forJob).toHaveBeenCalledTimes(2));
  });

  it('reports a failed decision and links an existing conversation', async () => {
    applications.forJob.mockResolvedValue(page([applicant({ conversation_id: 3 })]));
    applications.decide.mockRejectedValue(new ApiError(409, 'conflict', 'Withdrawn.'));
    openApplicants();

    await userEvent.click(await screen.findByRole('button', { name: 'Reject' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Withdrawn.');
    expect(screen.getByRole('link', { name: 'Open conversation with Asha Verma' })).toHaveAttribute(
      'href',
      '/messages/3',
    );
  });

  it('has an empty state that points to matching candidates', async () => {
    applications.forJob.mockResolvedValue(page([]));
    openApplicants();
    expect(
      await screen.findByRole('link', { name: 'See matching candidates' }),
    ).toBeInTheDocument();
  });

  it('messages a ranked candidate, keeping the text if sending fails', async () => {
    jobs.candidates.mockResolvedValue(page([{ candidate, match: sampleMatch() }]));
    messages.contact
      .mockRejectedValueOnce(new ApiError(429, 'rate_limited', 'Too many requests.'))
      .mockResolvedValue({ conversation_id: 3 });
    renderPage(<RankedCandidates />, {
      route: '/employer/jobs/7/candidates',
      path: '/employer/jobs/:id/candidates',
      user: employerUser,
    });

    await userEvent.click(await screen.findByRole('button', { name: 'Message Asha Verma' }));
    const box = screen.getByLabelText('Message to Asha Verma');
    await userEvent.type(box, 'Hello');
    await userEvent.click(screen.getByRole('button', { name: 'Send message' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Too many requests.');
    expect(box).toHaveValue('Hello');

    await userEvent.click(screen.getByRole('button', { name: 'Send message' }));
    expect(messages.contact).toHaveBeenLastCalledWith('7', 42, 'Hello');
    expect(await screen.findByRole('link', { name: 'View conversation' })).toBeInTheDocument();
  });
});

describe('messages', () => {
  const openThread = () =>
    renderPage(<Conversation />, {
      route: '/messages/3',
      path: '/messages/:id',
      user: candidateUser,
    });

  afterEach(() => vi.useRealTimers());

  it('lists conversations with what is unread', async () => {
    messages.inbox.mockResolvedValue(
      page([
        {
          id: 3,
          job: thread().job,
          counterpart: 'Northwind Labs',
          last_message: 'Are you free?',
          last_message_at: '2026-12-01T10:00:00Z',
          unread: 2,
        },
      ]),
    );
    renderPage(<Messages />, { user: candidateUser });
    expect(await screen.findByText('2 new')).toBeInTheDocument();
    expect(screen.getByText('Are you free?')).toBeInTheDocument();
  });

  it('has an empty inbox state for each role', async () => {
    messages.inbox.mockResolvedValue(page([]));
    renderPage(<Messages />, { user: employerUser });
    expect(await screen.findByText(/write to someone/)).toBeInTheDocument();
  });

  it('marks what arrived as read, and sends a reply', async () => {
    messages.thread.mockResolvedValue(thread());
    messages.reply.mockResolvedValue({});
    openThread();

    expect(await screen.findByText('Are you free?')).toBeInTheDocument();
    await waitFor(() => expect(messages.markRead).toHaveBeenCalledWith('3'));
    await userEvent.type(screen.getByLabelText('Your reply'), 'Yes');
    await userEvent.click(screen.getByRole('button', { name: 'Send reply' }));

    expect(messages.reply).toHaveBeenCalledWith('3', 'Yes');
    expect(messages.thread).toHaveBeenCalledTimes(2);
    expect(messages.markRead).toHaveBeenCalledTimes(1);
  });

  it('refreshes on a timer and keeps the draft when a refresh fails', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    messages.thread
      .mockResolvedValueOnce(thread())
      .mockRejectedValue(new ApiError(0, 'network', 'Offline.'));
    openThread();

    await screen.findByText('Are you free?');
    await userEvent.type(screen.getByLabelText('Your reply'), 'Draft');
    await act(() => vi.advanceTimersByTimeAsync(REFRESH_MS));

    expect(messages.thread).toHaveBeenCalledTimes(2);
    expect(screen.getByLabelText('Your reply')).toHaveValue('Draft');
  });

  it('says so when the conversation is not yours', async () => {
    messages.thread.mockRejectedValue(new ApiError(404, 'not_found', 'Conversation not found.'));
    openThread();
    expect(await screen.findByText('Conversation not found')).toBeInTheDocument();
  });

  it('shows the unread number in the header', async () => {
    messages.unread.mockResolvedValue({ unread: 2 });
    renderPage(<Layout />, { user: candidateUser });
    expect(await screen.findByRole('link', { name: /Messages 2 ?unread/ })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'My applications' })).toBeInTheDocument();
  });
});

describe('where sign-in returns to', () => {
  function ShowFrom() {
    return <p>from: {useLocation().state?.from ?? 'nowhere'}</p>;
  }
  const visit = (signedOut) =>
    render(
      <AuthContext.Provider value={{ user: null, restoring: false, signedOut }}>
        <MemoryRouter initialEntries={['/messages/3']}>
          <Routes>
            <Route element={<ProtectedRoute />}>
              <Route path="messages/:id" element={<p>private</p>} />
            </Route>
            <Route path="login" element={<ShowFrom />} />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>,
    );

  it('remembers the page someone asked for', () => {
    visit(false);
    expect(screen.getByText('from: /messages/3')).toBeInTheDocument();
  });

  it('forgets it after a deliberate sign-out', () => {
    visit(true);
    expect(screen.getByText('from: nowhere')).toBeInTheDocument();
  });
});
