/** Small fetch wrapper: base URL, bearer token, timeouts and one error type. */

export const API_URL = (import.meta.env.VITE_API_URL ?? 'http://localhost:8000').replace(/\/$/, '');
const PREFIX = '/api/v1';
const REQUEST_TIMEOUT_MS = 45_000; // a sleeping free-tier server can take a while to answer

export class ApiError extends Error {
  constructor(status, code, message, { fields = [], retryAfter = null } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.fields = fields;
    this.retryAfter = retryAfter;
  }

  /** Server-side validation messages keyed by field name, for showing next to inputs. */
  get fieldErrors() {
    return Object.fromEntries(this.fields.map((f) => [f.field.split('.')[0], f.message]));
  }
}

let token = null;
let onUnauthorized = () => {};

export function setToken(value) {
  token = value;
}

export function setUnauthorizedHandler(handler) {
  onUnauthorized = handler;
}

function buildUrl(path, params) {
  const url = new URL(`${API_URL}${PREFIX}${path}`);
  for (const [key, value] of Object.entries(params ?? {})) {
    for (const item of [].concat(value)) {
      if (item !== undefined && item !== null && item !== '' && item !== false) {
        url.searchParams.append(key, String(item));
      }
    }
  }
  return url;
}

async function parseError(response) {
  let body = null;
  try {
    body = await response.json();
  } catch {
    // The body was not JSON (for example a proxy error page); fall through to the default.
  }
  const error = body?.error;
  return new ApiError(
    response.status,
    error?.code ?? 'error',
    error?.message ?? 'Something went wrong. Please try again.',
    {
      fields: error?.fields ?? [],
      retryAfter: Number(response.headers.get('Retry-After')) || null,
    },
  );
}

export async function request(method, path, { params, body, signal } = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  signal?.addEventListener('abort', () => controller.abort());

  const headers = { Accept: 'application/json' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (token) headers.Authorization = `Bearer ${token}`;

  let response;
  try {
    response = await fetch(buildUrl(path, params), {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
    });
  } catch (cause) {
    if (signal?.aborted) throw cause;
    throw new ApiError(
      0,
      'network',
      'Could not reach the server. Check your connection and retry.',
    );
  } finally {
    clearTimeout(timer);
  }

  if (!response.ok) {
    const error = await parseError(response);
    if (error.status === 401 && token) onUnauthorized();
    throw error;
  }
  return response.status === 204 ? null : response.json();
}

export const get = (path, options) => request('GET', path, options);
export const post = (path, body, options) => request('POST', path, { ...options, body });
export const put = (path, body, options) => request('PUT', path, { ...options, body });
export const patch = (path, body, options) => request('PATCH', path, { ...options, body });
export const del = (path, options) => request('DELETE', path, options);
