import { del, get, post, put, patch } from './client';

export const auth = {
  login: (email, password) => post('/auth/login', { email, password }),
  register: (email, password, role) => post('/auth/register', { email, password, role }),
  logout: () => post('/auth/logout'),
  me: () => get('/auth/me'),
};

export const reference = {
  skills: (options) => get('/skills', options),
  locations: (q, options) => get('/locations', { ...options, params: { q, limit: 8 } }),
};

export const candidates = {
  getProfile: (options) => get('/candidates/me', options),
  saveProfile: (profile) => put('/candidates/me', profile),
  deleteProfile: () => del('/candidates/me'),
};

export const jobs = {
  search: (params, options) => get('/jobs/search', { ...options, params }),
  get: (id, options) => get(`/jobs/${id}`, options),
  mine: (params, options) => get('/jobs/mine', { ...options, params }),
  create: (job) => post('/jobs', job),
  update: (id, job) => patch(`/jobs/${id}`, job),
  close: (id) => post(`/jobs/${id}/close`),
  remove: (id) => del(`/jobs/${id}`),
  candidates: (id, params, options) => get(`/jobs/${id}/candidates`, { ...options, params }),
};
