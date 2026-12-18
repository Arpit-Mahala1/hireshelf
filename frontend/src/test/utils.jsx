import { render } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { vi } from 'vitest';
import { AuthContext } from '../context/AuthContext';

export const candidateUser = { id: 1, email: 'asha@example.com', role: 'candidate' };
export const employerUser = { id: 2, email: 'boss@example.com', role: 'employer' };

/** Renders a page inside a router and a fake auth context. `path` enables route params. */
export function renderPage(ui, { route = '/', path = '*', user = null, auth = {} } = {}) {
  const value = {
    user,
    restoring: false,
    sessionEnded: false,
    signIn: vi.fn(),
    register: vi.fn(),
    signOut: vi.fn(),
    ...auth,
  };
  const view = render(
    <AuthContext.Provider value={value}>
      <MemoryRouter initialEntries={[route]}>
        <Routes>
          <Route path={path} element={ui} />
          <Route path="*" element={<p>elsewhere: another route</p>} />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  );
  return { auth: value, ...view };
}

export const sampleMatch = (overrides = {}) => ({
  score: 82,
  summary: 'Score 82: 3/3 required skills, experience fits.',
  reasons: [
    'Matched 3 of 3 required skills: Python, React, SQL.',
    'Also lists JavaScript.',
    'Experience of 1 year fits the 0-2 years range.',
  ],
  components: [
    { key: 'required_skills', label: 'Required skills', weight: 55, fit: 1, points: 55 },
    { key: 'experience', label: 'Experience', weight: 15, fit: 1, points: 15 },
  ],
  matched_required: ['Python', 'React', 'SQL'],
  missing_required: [],
  matched_nice: [],
  extra_skills: ['JavaScript'],
  ...overrides,
});

export const sampleJob = (overrides = {}) => ({
  id: 7,
  title: 'Junior Full Stack Developer',
  company: 'Northwind Labs',
  location: { id: 1, label: 'Bengaluru, Karnataka', country: 'India' },
  job_type: 'job',
  is_remote: false,
  min_exp: 0,
  max_exp: 2,
  status: 'open',
  required_skills: [
    { id: 1, name: 'Python' },
    { id: 2, name: 'React' },
    { id: 3, name: 'SQL' },
  ],
  nice_skills: [],
  created_at: '2026-11-20T10:00:00Z',
  ...overrides,
});

export const page = (items, overrides = {}) => ({
  items,
  page: 1,
  page_size: 10,
  total: items.length,
  total_pages: items.length ? 1 : 0,
  truncated: false,
  ...overrides,
});
