import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError, get, post, setToken, setUnauthorizedHandler } from './client';

const jsonResponse = (body, init = {}) =>
  new Response(body === null ? null : JSON.stringify(body), {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
    ...init,
  });

describe('api client', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn());
    setToken(null);
    setUnauthorizedHandler(() => {});
  });
  afterEach(() => vi.unstubAllGlobals());

  it('sends repeated query parameters and skips empty values', async () => {
    fetch.mockResolvedValue(jsonResponse({ ok: true }));
    await get('/jobs/search', {
      params: { skills: ['Python', 'SQL'], remote: false, job_type: '', page: 2 },
    });
    const url = new URL(fetch.mock.calls[0][0]);
    expect(url.pathname).toBe('/api/v1/jobs/search');
    expect(url.searchParams.getAll('skills')).toEqual(['Python', 'SQL']);
    expect(url.searchParams.get('page')).toBe('2');
    expect(url.searchParams.has('remote')).toBe(false);
    expect(url.searchParams.has('job_type')).toBe(false);
  });

  it('adds the bearer token and a JSON body', async () => {
    setToken('abc123');
    fetch.mockResolvedValue(jsonResponse({ ok: true }));
    await post('/jobs', { title: 'x' });
    const [, init] = fetch.mock.calls[0];
    expect(init.headers.Authorization).toBe('Bearer abc123');
    expect(init.headers['Content-Type']).toBe('application/json');
    expect(init.body).toBe('{"title":"x"}');
  });

  it('returns null for 204 responses', async () => {
    fetch.mockResolvedValue(new Response(null, { status: 204 }));
    expect(await post('/auth/logout')).toBeNull();
  });

  it('turns the error body into an ApiError with field messages', async () => {
    fetch.mockResolvedValue(
      jsonResponse(
        {
          error: {
            code: 'validation_error',
            message: 'Some fields need fixing.',
            fields: [{ field: 'skills.0.name', message: 'Unknown skill: Foo' }],
          },
        },
        { status: 422 },
      ),
    );
    const error = await post('/candidates/me', {}).catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(422);
    expect(error.fieldErrors).toEqual({ skills: 'Unknown skill: Foo' });
  });

  it('keeps the Retry-After value for rate limits', async () => {
    fetch.mockResolvedValue(
      jsonResponse(
        { error: { code: 'rate_limited', message: 'Slow down.' } },
        { status: 429, headers: { 'Retry-After': '30', 'Content-Type': 'application/json' } },
      ),
    );
    const error = await post('/auth/login', {}).catch((e) => e);
    expect(error.retryAfter).toBe(30);
  });

  it('copes with a non-JSON error page', async () => {
    fetch.mockResolvedValue(new Response('<html>Bad gateway</html>', { status: 502 }));
    const error = await get('/skills').catch((e) => e);
    expect(error.status).toBe(502);
    expect(error.message).toMatch(/something went wrong/i);
  });

  it('reports a network failure in plain words', async () => {
    fetch.mockRejectedValue(new TypeError('Failed to fetch'));
    const error = await get('/skills').catch((e) => e);
    expect(error.code).toBe('network');
    expect(error.message).toMatch(/could not reach the server/i);
  });

  it('calls the unauthorized handler on 401 only when a token was sent', async () => {
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    fetch.mockResolvedValue(
      jsonResponse({ error: { code: 'unauthorized', message: 'no' } }, { status: 401 }),
    );
    await get('/auth/me').catch(() => {});
    expect(handler).not.toHaveBeenCalled();
    setToken('expired');
    await get('/auth/me').catch(() => {});
    expect(handler).toHaveBeenCalledOnce();
  });
});
