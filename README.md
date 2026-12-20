# Hireshelf

Hireshelf matches candidates with jobs and internships. Candidates list their skills and experience, employers post openings, and every pairing gets a score from 0 to 100 together with the reasons for it: which required skills matched, which are missing, and how experience, location and job type affected the result.

It is built to stay fast at 100,000 candidates and 10,000 jobs on a single SQLite file, and the project documents where that approach stops working.

![Job search results with a score and the breakdown opened](docs/screenshots/match-explanation.png)

| | |
|---|---|
| Live app | https://hireshelf.vercel.app |
| API docs | https://hireshelf-api.onrender.com/docs |
| Source | this repository |

The demo site runs on free hosting. The server sleeps when idle and the first request after a sleep can take about a minute; the app shows a "server is waking up" message while it retries. **Anything registered on the live site disappears when the server restarts**, because the free disk is not persistent. Each restart starts again from the dataset built into the server image. The free instance has a tenth of a CPU, so signing in, searching and ranking take a few seconds there.

## Demo accounts

| Role | Email | Password |
|---|---|---|
| Candidate | `demo.candidate@example.com` | `demo-candidate-2026` |
| Employer | `demo.employer@example.com` | `demo-employer-2026` |

The live site holds 100,000 generated candidates and 10,000 generated jobs; the small database committed for local runs holds 2,000 and 500. All names, companies and addresses are made up. The other accounts in it have no usable password.

## What it does

- Register and sign in as a candidate or an employer. Every endpoint checks the role.
- Skills are picked from a list of 1,207 in 34 categories, from programming and spoken languages to healthcare and skilled trades. Type to search, or browse by category.
- **Candidates** keep one profile: skills (with optional years each), total experience, preferred locations and a job-or-internship preference. They can edit or delete it.
- **Employers** create, edit, close and delete jobs: title, company, description, required and nice-to-have skills, experience range, location, type and a remote flag.
- **Candidates search jobs** by skills, location, type and experience. Results are ranked by match score and paginated.
- **Employers see ranked candidates** for each of their jobs, paginated.
- **Candidates apply** to a job with an optional note, follow the status of each application and can withdraw it.
- **Employers review applicants** ranked by match score, and shortlist or reject them.
- **Employers contact candidates** with in-app messages: applicants, or anyone who has one of the job's required skills. Candidates reply in the app. Neither side sees the other's email address.
- Every result carries the score, a per-component breakdown, plain-English reasons and the missing skills. The scoring rules are in [docs/MATCHING.md](docs/MATCHING.md).

## Try applying and messaging

1. Sign in as the demo candidate. **Messages** shows one unread note from the employer. Open a job such as *Junior Full Stack Developer* and choose **Apply for this job**.
2. Sign out and sign in as the demo employer. In **My jobs**, open **Applicants** for that job, shortlist the new applicant and send a message.
3. Sign back in as the candidate to see the new status and reply.

## Screenshots

| Employer: ranked candidates | Candidate: profile |
|---|---|
| ![Ranked candidates for a job](docs/screenshots/ranked-candidates.png) | ![Candidate profile form](docs/screenshots/profile.png) |

| Employer: applicants | Messages |
|---|---|
| ![Applicants ranked by score](docs/screenshots/applicants.png) | ![A conversation between employer and candidate](docs/screenshots/messages.png) |

More in [docs/screenshots](docs/screenshots), including the [phone layout](docs/screenshots/job-search-mobile.png) and the [load test run](docs/screenshots/load-test.png).

## Quick start

You need Python 3.12 and Node 22.

```bash
# Backend
cd backend
python -m venv .venv
.venv/Scripts/activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
cp ../.env.example .env           # then set JWT_SECRET (see below)
python -m scripts.prepare_db      # copies the demo database and migrates it
uvicorn app.main:app --reload     # http://localhost:8000/docs

# Frontend, in a second terminal
cd frontend
npm ci
cp .env.example .env
npm run dev                       # http://localhost:5173
```

Generate a secret with `python -c "import secrets; print(secrets.token_urlsafe(48))"`.

With Docker instead: copy `.env.example` to `.env`, set `JWT_SECRET`, run `docker compose up --build`, and open http://localhost:5173.

### Generating a large dataset

The committed demo database is small on purpose (the Docker image generates the full size while it builds). To reproduce the 100,000 / 10,000 numbers in [docs/PERFORMANCE.md](docs/PERFORMANCE.md):

```bash
cd backend
python -m scripts.seed --db data/full.db --candidates 100000 --jobs 10000 \
    --demo-accounts --loadtest-users 50 --reset      # about 30 seconds, 80 MB
DATABASE_URL=sqlite:///./data/full.db uvicorn app.main:app
python -m scripts.benchmark --db data/full.db        # query plans and timings
```

`data/full.db` is git-ignored. The load test is described in [docs/PERFORMANCE.md](docs/PERFORMANCE.md). Run it against a local server only.

## Environment variables

Backend (`backend/.env` locally, the host's dashboard when deployed):

| Variable | Default | Meaning |
|---|---|---|
| `JWT_SECRET` | none, required | Signing key, at least 32 characters. The app refuses to start without it. |
| `ACCESS_TOKEN_MINUTES` | `60` | Token lifetime. |
| `DATABASE_URL` | `sqlite:///./hireshelf.db` | SQLite file. |
| `CORS_ORIGINS` | `http://localhost:5173` | Exact frontend origins, comma separated. Wildcards are rejected. |
| `TRUSTED_PROXY_COUNT` | `0` | Reverse proxies in front of the app, used to read the real client IP for rate limits. |
| `APP_ENV` | `development` | `production` turns on HSTS. |
| `AUTH_RATE_LIMIT` | `10/minute` | Login and register, per client IP. |
| `SEARCH_RATE_LIMIT` | `60/minute` | Job search and candidate ranking, per user. |
| `MESSAGE_RATE_LIMIT` | `20/minute` | Applying and sending messages, per user. |
| `LOGIN_FAILURES_PER_ACCOUNT` | `8` | Wrong passwords before an account locks. |
| `LOGIN_LOCKOUT_SECONDS` | `900` | How long the lock lasts. |
| `CACHE_TTL_SECONDS` | `60` | Lifetime of cached search and ranking results. |

Frontend (`frontend/.env`, set at build time):

| Variable | Meaning |
|---|---|
| `VITE_API_URL` | Base URL of the API, no trailing slash. |

## Running the tests

```bash
cd backend
pytest --cov=app                  # 312 tests, coverage gate at 80% (currently 99%)
ruff check . && black --check .

cd frontend
npm test                          # 95 tests
npm run lint && npm run format:check
```

What is covered, and what is not, is in [docs/TESTING.md](docs/TESTING.md). CI runs all of this plus `pip-audit` and `npm audit` on every push ([.github/workflows/ci.yml](.github/workflows/ci.yml)).

## Project structure

```text
backend/
  app/
    core/           settings, database engine, cache, rate limiting, security headers, errors
    models/         SQLAlchemy tables
    schemas/        Pydantic request and response models, with all input limits
    repositories/   the only place SQL is written, including the shortlist queries
    services/       business rules; services/matching/ holds the scoring code and its weights
    routers/        HTTP endpoints, role checks, rate-limit hooks
    data/           skill and city lists, seed archetypes
  alembic/          migrations
  scripts/          seed, benchmark, prepare_db
  tests/            unit, integration, security
  data/demo.db      the bundled demo database
  locustfile.py     load test
frontend/
  src/
    api/            fetch client and endpoint functions
    components/     shared UI pieces
    context/        auth state
    hooks/          data loading, debounce, server wake-up
    pages/          one file per screen
    styles/         design tokens, base and component CSS
docs/               architecture, API, matching, performance, security, testing, decisions, deployment
```

## Documentation

- [Architecture](docs/ARCHITECTURE.md): components, data model, request flow
- [API](docs/API.md): every endpoint, plus the generated OpenAPI at `/docs`
- [Matching](docs/MATCHING.md): the score, with worked examples
- [Performance](docs/PERFORMANCE.md): query plans, timings, load test, limits of SQLite
- [Security](docs/SECURITY.md): threat model and what is tested
- [Testing](docs/TESTING.md)
- [Decisions](docs/DECISIONS.md): why things are built the way they are
- [Deployment](docs/DEPLOYMENT.md): Vercel, Render and a final checklist
