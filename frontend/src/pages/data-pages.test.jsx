import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../api/client';
import {
  candidateUser,
  employerUser,
  page,
  renderPage,
  sampleJob,
  sampleMatch,
} from '../test/utils';
import EmployerJobs from './EmployerJobs';
import JobDetail from './JobDetail';
import JobForm from './JobForm';
import JobSearch from './JobSearch';
import Profile from './Profile';
import RankedCandidates from './RankedCandidates';

vi.mock('../api/endpoints', () => ({
  jobs: {
    search: vi.fn(),
    get: vi.fn(),
    mine: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    close: vi.fn(),
    remove: vi.fn(),
    candidates: vi.fn(),
  },
  candidates: { getProfile: vi.fn(), saveProfile: vi.fn(), deleteProfile: vi.fn() },
  reference: {
    skills: vi.fn().mockResolvedValue([
      { id: 1, name: 'Python' },
      { id: 2, name: 'React' },
      { id: 3, name: 'SQL' },
    ]),
    locations: vi
      .fn()
      .mockResolvedValue([{ id: 1, label: 'Bengaluru, Karnataka', country: 'India' }]),
  },
}));
import { candidates, jobs } from '../api/endpoints';

const profile = {
  id: 1,
  full_name: 'Asha Verma',
  total_experience_years: 1,
  job_type_pref: 'job',
  skills: [{ id: 1, name: 'Python', years: 1 }],
  locations: [],
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
};
const fullJob = () => ({
  job: { ...sampleJob(), description: 'x'.repeat(30), updated_at: '' },
  match: null,
});

beforeEach(() => vi.clearAllMocks());

describe('JobSearch', () => {
  const open = () =>
    renderPage(<JobSearch />, { route: '/jobs', path: '/jobs', user: candidateUser });

  beforeEach(() => {
    // Braces matter: Vitest runs a function returned from beforeEach as a teardown hook.
    candidates.getProfile.mockResolvedValue(profile);
  });

  it('shows a loading state, then ranked results with the score and reasons', async () => {
    jobs.search.mockResolvedValue(page([{ job: sampleJob(), match: sampleMatch() }]));
    open();
    expect(screen.getByRole('status')).toHaveTextContent('Loading your profile');
    const link = await screen.findByRole('link', { name: 'Junior Full Stack Developer' });
    const card = link.closest('li');
    expect(within(card).getByRole('meter')).toHaveAttribute('aria-valuenow', '82');
    expect(within(card).getByText('Why this score')).toBeInTheDocument();
    expect(await screen.findByRole('heading', { name: '1 matching job' })).toBeInTheDocument();
  });

  it('shows an empty state when nothing matches', async () => {
    jobs.search.mockResolvedValue(page([]));
    open();
    expect(await screen.findByText('No matching jobs')).toBeInTheDocument();
  });

  it('shows the error with a retry that works', async () => {
    jobs.search.mockRejectedValueOnce(
      new ApiError(500, 'server_error', 'Something went wrong on our side.'),
    );
    jobs.search.mockResolvedValue(page([{ job: sampleJob(), match: sampleMatch() }]));
    open();
    expect(await screen.findByRole('alert')).toHaveTextContent('Something went wrong on our side.');
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(
      await screen.findByRole('link', { name: 'Junior Full Stack Developer' }),
    ).toBeInTheDocument();
  });

  it('asks new candidates to create a profile first', async () => {
    candidates.getProfile.mockRejectedValue(new ApiError(404, 'profile_required', 'No profile.'));
    open();
    expect(await screen.findByText('Create your profile first')).toBeInTheDocument();
    expect(jobs.search).not.toHaveBeenCalled();
  });

  it('requests the next page and says when results were capped', async () => {
    jobs.search.mockResolvedValue(
      page([{ job: sampleJob(), match: sampleMatch() }], {
        total: 1000,
        total_pages: 100,
        truncated: true,
      }),
    );
    open();
    expect(
      await screen.findByRole('heading', { name: 'The best 1,000 matches' }),
    ).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Next' }));
    await waitFor(() =>
      expect(jobs.search).toHaveBeenLastCalledWith(
        expect.objectContaining({ page: 2, page_size: 10 }),
        expect.anything(),
      ),
    );
  });

  it('sends the chosen filters to the server', async () => {
    jobs.search.mockResolvedValue(page([]));
    open();
    await screen.findByText('No matching jobs');
    await userEvent.selectOptions(screen.getByLabelText('Type'), 'internship');
    await userEvent.click(screen.getByLabelText('Remote jobs only'));
    await userEvent.click(screen.getByRole('button', { name: 'Search' }));
    await waitFor(() =>
      expect(jobs.search).toHaveBeenLastCalledWith(
        expect.objectContaining({ job_type: 'internship', remote: 'true' }),
        expect.anything(),
      ),
    );
  });

  it('rejects a bad experience value before searching', async () => {
    jobs.search.mockResolvedValue(page([]));
    open();
    await screen.findByText('No matching jobs');
    const calls = jobs.search.mock.calls.length;
    await userEvent.type(screen.getByLabelText('Experience on offer'), '99');
    await userEvent.click(screen.getByRole('button', { name: 'Search' }));
    expect(screen.getByText('Enter a number from 0 to 60.')).toBeInTheDocument();
    expect(jobs.search.mock.calls.length).toBe(calls);
  });
});

describe('JobDetail and untrusted text', () => {
  it('renders hostile job text as text, never as markup', async () => {
    const hostile = '<script>window.hacked = 1</script><img src=x onerror="window.hacked = 2">';
    jobs.get.mockResolvedValue({
      job: {
        ...sampleJob({ title: hostile, company: hostile }),
        description: hostile,
        updated_at: '',
      },
      match: null,
    });
    const { container } = renderPage(<JobDetail />, {
      route: '/jobs/7',
      path: '/jobs/:id',
      user: candidateUser,
    });
    expect(await screen.findByRole('heading', { level: 1 })).toHaveTextContent('<script>');
    expect(container.querySelector('script')).toBeNull();
    expect(container.querySelector('img')).toBeNull();
    expect(window.hacked).toBeUndefined();
  });

  it('shows a clear message when the job is gone', async () => {
    jobs.get.mockRejectedValue(new ApiError(404, 'not_found', 'Job not found.'));
    renderPage(<JobDetail />, { route: '/jobs/9', path: '/jobs/:id', user: candidateUser });
    expect(await screen.findByRole('heading', { name: 'Job not found' })).toBeInTheDocument();
  });
});

describe('Profile', () => {
  const open = () =>
    renderPage(<Profile />, { route: '/profile', path: '/profile', user: candidateUser });

  it('starts as an empty create form when there is no profile', async () => {
    candidates.getProfile.mockRejectedValue(new ApiError(404, 'profile_required', 'No profile.'));
    open();
    expect(await screen.findByRole('heading', { name: 'Create your profile' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Delete profile' })).not.toBeInTheDocument();
  });

  it('explains each missing field in words', async () => {
    candidates.getProfile.mockRejectedValue(new ApiError(404, 'profile_required', 'No profile.'));
    open();
    await userEvent.click(await screen.findByRole('button', { name: 'Save profile' }));
    expect(screen.getByText('Enter your full name.')).toBeInTheDocument();
    expect(screen.getByText(/Enter your years of experience/)).toBeInTheDocument();
    expect(screen.getByText(/Add at least one skill/)).toBeInTheDocument();
    expect(candidates.saveProfile).not.toHaveBeenCalled();
  });

  it('saves a valid profile in the shape the API expects', async () => {
    candidates.getProfile.mockResolvedValue(profile);
    candidates.saveProfile.mockResolvedValue(profile);
    open();
    const name = await screen.findByLabelText('Full name');
    expect(name).toHaveValue('Asha Verma');
    await userEvent.clear(name);
    await userEvent.type(name, "Asha O'Verma");
    await userEvent.click(screen.getByRole('button', { name: 'Save profile' }));
    await waitFor(() =>
      expect(candidates.saveProfile).toHaveBeenCalledWith({
        full_name: "Asha O'Verma",
        total_experience_years: 1,
        job_type_pref: 'job',
        skills: [{ name: 'Python', years: 1 }],
        location_ids: [],
      }),
    );
    expect(await screen.findByText('Profile saved.')).toBeInTheDocument();
  });

  it('rejects names with markup characters', async () => {
    candidates.getProfile.mockResolvedValue(profile);
    open();
    const name = await screen.findByLabelText('Full name');
    await userEvent.clear(name);
    await userEvent.type(name, '<b>Asha</b>');
    await userEvent.click(screen.getByRole('button', { name: 'Save profile' }));
    expect(screen.getByText(/letters, spaces, apostrophes/)).toBeInTheDocument();
    expect(candidates.saveProfile).not.toHaveBeenCalled();
  });

  it('deletes the profile after confirmation', async () => {
    candidates.getProfile.mockResolvedValueOnce(profile);
    candidates.getProfile.mockRejectedValue(new ApiError(404, 'profile_required', 'No profile.'));
    candidates.deleteProfile.mockResolvedValue(null);
    open();
    await userEvent.click(await screen.findByRole('button', { name: 'Delete profile' }));
    expect(candidates.deleteProfile).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: 'Yes, delete' }));
    expect(await screen.findByRole('heading', { name: 'Create your profile' })).toBeInTheDocument();
  });
});

describe('Employer pages', () => {
  const employerRoute = (ui, route, path) => renderPage(ui, { route, path, user: employerUser });

  it('lists jobs and closes one after confirmation', async () => {
    jobs.mine.mockResolvedValue(page([sampleJob()], { page_size: 15 }));
    jobs.close.mockResolvedValue({});
    employerRoute(<EmployerJobs />, '/employer/jobs', '/employer/jobs');
    const link = await screen.findByRole('link', { name: 'Junior Full Stack Developer' });
    const row = link.closest('tr');
    expect(within(row).getByText('Open')).toBeInTheDocument();
    await userEvent.click(within(row).getByRole('button', { name: 'Close' }));
    await userEvent.click(within(row).getByRole('button', { name: 'Yes, close' }));
    await waitFor(() => expect(jobs.close).toHaveBeenCalledWith(7));
    expect(await screen.findByText('Job closed.')).toBeInTheDocument();
  });

  it('shows an empty state for employers with no jobs', async () => {
    jobs.mine.mockResolvedValue(page([]));
    employerRoute(<EmployerJobs />, '/employer/jobs', '/employer/jobs');
    expect(await screen.findByText('No jobs yet')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Post your first job' })).toBeInTheDocument();
  });

  it('validates the job form with specific messages', async () => {
    employerRoute(<JobForm />, '/employer/jobs/new', '/employer/jobs/new');
    await userEvent.click(await screen.findByRole('button', { name: 'Post job' }));
    expect(screen.getByText(/job title of at least 3/)).toBeInTheDocument();
    expect(screen.getByText('Enter the company name.')).toBeInTheDocument();
    expect(screen.getByText(/at least 20 characters/)).toBeInTheDocument();
    expect(screen.getByText('Add at least one required skill.')).toBeInTheDocument();
    expect(screen.getByText(/Choose a location, or mark the job as remote/)).toBeInTheDocument();
    expect(jobs.create).not.toHaveBeenCalled();
  });

  it('catches a maximum below the minimum', async () => {
    employerRoute(<JobForm />, '/employer/jobs/new', '/employer/jobs/new');
    const min = await screen.findByLabelText('Minimum years of experience');
    await userEvent.clear(min);
    await userEvent.type(min, '5');
    const max = screen.getByLabelText('Maximum years of experience');
    await userEvent.clear(max);
    await userEvent.type(max, '2');
    await userEvent.click(screen.getByRole('button', { name: 'Post job' }));
    expect(screen.getByText('The maximum cannot be lower than the minimum.')).toBeInTheDocument();
  });

  it('loads an existing job into the edit form', async () => {
    jobs.get.mockResolvedValue(fullJob());
    employerRoute(<JobForm />, '/employer/jobs/7/edit', '/employer/jobs/:id/edit');
    expect(await screen.findByLabelText('Job title')).toHaveValue('Junior Full Stack Developer');
    expect(screen.getByRole('button', { name: 'Remove Python' })).toBeInTheDocument();
  });

  it('ranks candidates without showing any email address', async () => {
    jobs.get.mockResolvedValue(fullJob());
    jobs.candidates.mockResolvedValue(
      page([
        {
          candidate: {
            id: 4,
            full_name: 'Priya Nair',
            total_experience_years: 2,
            job_type_pref: 'either',
            skills: [{ id: 1, name: 'Python', years: 2 }],
            locations: [{ id: 1, label: 'Bengaluru, Karnataka', country: 'India' }],
          },
          match: sampleMatch({ score: 91 }),
        },
      ]),
    );
    const { container } = employerRoute(
      <RankedCandidates />,
      '/employer/jobs/7/candidates',
      '/employer/jobs/:id/candidates',
    );
    expect(await screen.findByRole('heading', { name: 'Priya Nair' })).toBeInTheDocument();
    expect(screen.getByRole('meter')).toHaveAttribute('aria-valuenow', '91');
    expect(container.textContent).not.toMatch(/@/);
  });

  it('shows an empty state when no candidates match', async () => {
    jobs.get.mockResolvedValue(fullJob());
    jobs.candidates.mockResolvedValue(page([]));
    employerRoute(
      <RankedCandidates />,
      '/employer/jobs/7/candidates',
      '/employer/jobs/:id/candidates',
    );
    expect(await screen.findByText('No matching candidates yet')).toBeInTheDocument();
  });
});
