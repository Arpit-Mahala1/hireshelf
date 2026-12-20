# Testing

| Suite | Tool | Tests | Coverage |
|---|---|---|---|
| Backend | pytest | 312 | 99% of `app/` (CI fails under 80%) |
| Frontend | Vitest and React Testing Library | 95 | 85% of statements |
| Load | Locust | scenario, not pass/fail | see [PERFORMANCE.md](PERFORMANCE.md) |

Run everything the way CI does:

```bash
cd backend
pip install -r requirements-dev.txt
ruff check . && black --check .
pytest --cov=app --cov-report=term-missing
pip-audit -r requirements.txt

cd ../frontend
npm ci
npm run lint && npm run format:check
npm run test:coverage
npm run build
npm audit --audit-level=high
```

The backend needs no environment variables for tests: `tests/conftest.py` sets a test secret, cheap hashing parameters and disables rate limits by default. The security tests turn the limits back on.

## Backend

```text
tests/
  unit/           pure functions, no database
  integration/    the real app, a real SQLite file, through HTTP
  security/       attacks, as a user or an anonymous caller would send them
  conftest.py     fixtures; factories.py and helpers.py build data
```

**How the database is handled.** A template database is built once per session (schema plus the skill and city lists). Each test gets its own copy of that file, so tests are isolated, can run in any order, and use the real SQLite engine with its real constraints rather than a mock. A copy takes milliseconds.

### Unit tests

- `test_scoring.py`: the scoring function. Perfect and zero matches, partial matches, the rescaling when a job has no nice-to-have skills, both sides of the experience curve at and beyond its edges, remote jobs, unknown preferences, tie-breaking, the weights adding to 100, and that points add up to the score.
- `test_seed_data.py`: the skill and city lists have no duplicates and valid names.

### Integration tests

One file per area, exercising every endpoint with valid input, invalid input, wrong role and missing data:

| File | Covers |
|---|---|
| `test_auth.py` | register, login, logout, `me`, duplicate email, validation messages |
| `test_candidates.py` | profile create, replace, partial update, delete, skill and location validation |
| `test_jobs.py` | create, read, update, close, delete, ownership, validation rules |
| `test_search.py` | job search by skills, filters, pagination, empty results, the `truncated` flag |
| `test_ranking.py` | ranked candidates for a job, paging, ordering, no contact data |
| `test_reference.py` | skill and location lookup |
| `test_applications.py` | apply, withdraw, apply again, shortlist and reject, ranking of applicants, ownership, cascading deletes |
| `test_messages.py` | contact, reply, unread counts, who may be contacted, outsiders, closed jobs, no email in any response |
| `test_migrations.py` | the Alembic migration produces exactly the schema the models describe |
| `test_prepare_db.py` | the start-up step installs the demo database, leaves an existing one alone, and the committed demo database has the two documented logins |
| `test_query_counts.py` | statement counts per endpoint stay within budget and do not grow with page size (the N+1 guard), and a repeated search hits the cache |
| `test_shortlist.py` | correctness of the SQL shortlist, below |

**The shortlist tests** are the ones that protect the ranking. On a generated dataset of 700 candidates and 500 jobs with skewed skill popularity:

- the SQL score equals the Python score for every row, both directions;
- the shortlist, in both directions, equals what you get by scoring *everyone* in Python and taking the top N, with the cut applied and without, and with filters, using the documented ordering (score, required matches, id);
- the plan starts at the skill index.

The cut tests set the shortlist size to 40, 100 and 300, so the shortlist really is truncated. That exercises the same top-N logic that the production size of 1,000 relies on.

### Security tests

Written from the threat list in [SECURITY.md](SECURITY.md), one test per row where it can be tested:

- **Authentication:** missing and malformed headers, tampered signature, swapped payload, wrong key, `alg: none`, expired token, no expiry, deleted user, non-numeric subject, forged role claim, logged-out token, hash format, over-long passwords, identical login errors, refusal to start without a strong secret.
- **Authorization:** every endpoint rejects anonymous callers; each role is refused on the other role's endpoints; employers cannot read, change, close or delete each other's jobs; missing and not-owned jobs look the same; no endpoint exposes a profile by id; mass assignment is blocked; employers never see contact data.
- **Injection and XSS:** SQL payloads in every kind of input; hostile text is rejected where a strict format exists and stored and returned verbatim, never executed, where free text is allowed; script payloads come back as JSON, never HTML; validation errors do not reflect input.
- **Limits and abuse:** oversized and chunked bodies, field limits, page size cap, rate limits on sign-in, register, search, ranking, applying and messaging, account lockout and its reset, spoofed `X-Forwarded-For` with and without a trusted proxy.
- **Headers and errors:** security headers on every response, HSTS in production, the looser policy only on the docs page, CORS allow and refuse, generic 500 body, standard validation shape, no secrets in the OpenAPI document.

## Frontend

| File | Covers |
|---|---|
| `api/client.test.js` | query strings, token header, error mapping and field errors, retry-after, non-JSON error pages, network failure, the 401 handler |
| `context/AuthContext.test.jsx` | token kept in `sessionStorage` only, session restore, dropping a token the server rejects, local sign-out when the server call fails |
| `hooks/hooks.test.jsx` | stale-response protection in `useAsync`, debounce |
| `components/*.test.jsx` | score bar and its accessible meter role, match details, pagination, form fields, confirm button, candidate card, skill picker, the server wake-up gate, protected routes |
| `pages/auth.test.jsx` | login and register validation, server messages, redirect to the right home page, demo logins, rate-limit and session-ended messages |
| `pages/data-pages.test.jsx` | job search, job detail, employer job list, job form, ranked candidates and profile: loading, empty and error states, retry, paging |
| `pages/engagement.test.jsx` | applying from the job page, my applications, the applicants page, contacting a candidate, the inbox and conversation, the unread badge, where sign-in returns to |
| `security.test.js` | the source contains no `dangerouslySetInnerHTML`, `eval` or `localStorage` |

Tests query by role and accessible name, as a user or a screen reader would, instead of by CSS class.

## Not tested, and why

- **End-to-end browser tests are not part of the suite.** The full flow was exercised by hand in a real browser against a local server and a production build with the strict CSP, and screenshots in the docs come from that, but there is no automated Playwright run in CI.
- **The Docker images are built in CI but not exercised beyond starting the API and calling `/health`.**
- **Frontend coverage is 85%.** The gaps are mostly error branches of pages that the tests reach only on the common path.
- **Load behaviour is measured, not asserted.** Timings depend on the machine, so they are not pass/fail tests.
- **Deployed environment.** Nothing in the suite talks to Vercel or Render. The deployment checklist in [DEPLOYMENT.md](DEPLOYMENT.md) covers what to verify by hand.
