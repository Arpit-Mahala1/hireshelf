# Architecture

Hireshelf is a single-page React app talking to a FastAPI service that stores everything in one SQLite file. There is no queue, no search engine and no separate cache server. [DECISIONS.md](DECISIONS.md) explains why, and [PERFORMANCE.md](PERFORMANCE.md) says where that stops being enough.

## Components

```mermaid
flowchart LR
    Browser["Browser<br/>React SPA (Vercel)"]
    subgraph API["FastAPI service (Render)"]
        MW["Middleware<br/>security headers, body cap, CORS"]
        R["Routers<br/>auth, role checks, rate limits"]
        S["Services<br/>business rules, matching"]
        Repo["Repositories<br/>all SQL"]
        Cache["In-memory cache<br/>skill catalogue, ranked results"]
    end
    DB[("SQLite<br/>WAL mode")]

    Browser -- "HTTPS, JSON, Bearer token" --> MW --> R --> S
    S --> Cache
    S --> Repo --> DB
```

Layers only call downward. Routers never write SQL, repositories never raise HTTP errors, and the scoring code has no imports from the database layer, so it can be tested with plain objects.

| Layer | Folder | Responsibility |
|---|---|---|
| Routers | `app/routers` | Parse the request, require a role, apply rate limits, call one service function. |
| Schemas | `app/schemas` | Request and response shapes. Every input length and character rule lives here. |
| Services | `app/services` | Rules such as "an employer may only touch their own jobs", and the matching pipeline. |
| Matching | `app/services/matching` | `weights.py` (all tunable numbers), `scoring.py` (pure function), `explain.py` (reasons). |
| Repositories | `app/repositories` | Queries. `shortlists.py` and `sql_score.py` hold the two performance-critical statements. |
| Models | `app/models` | SQLAlchemy tables, constraints and indexes. |
| Core | `app/core` | Settings, engine, cache, rate limiter, JWT and password hashing, error types, middleware. |

The frontend follows the same idea: `api/` holds the only code that calls `fetch`, `pages/` composes `components/`, and `hooks/` wraps loading state.

## Data model

```mermaid
erDiagram
    users ||--o| candidate_profiles : "has one"
    users ||--o{ jobs : "posts"
    users ||--o{ revoked_tokens : "logs out"
    candidate_profiles ||--o{ candidate_skills : lists
    candidate_profiles ||--o{ candidate_locations : prefers
    jobs ||--o{ job_skills : requires
    skills ||--o{ candidate_skills : ""
    skills ||--o{ job_skills : ""
    locations ||--o{ candidate_locations : ""
    locations ||--o{ jobs : "located in"
    jobs ||--o{ applications : receives
    candidate_profiles ||--o{ applications : sends
    jobs ||--o{ conversations : "is about"
    candidate_profiles ||--o{ conversations : "takes part"
    conversations ||--o{ messages : holds

    users {
        int id PK
        string email UK
        string password_hash
        string role "candidate or employer"
    }
    candidate_profiles {
        int id PK
        int user_id UK
        string full_name
        float total_experience_years
        string job_type_pref "job, internship or either"
    }
    candidate_skills {
        int candidate_id PK
        int skill_id PK
        float years "optional"
    }
    jobs {
        int id PK
        int employer_id FK
        string title
        string company
        text description
        int min_exp
        int max_exp
        int location_id FK "null when remote"
        string job_type "job or internship"
        bool is_remote
        string status "open or closed"
        int required_count "denormalised"
        int nice_count "denormalised"
    }
    job_skills {
        int job_id PK
        int skill_id PK
        bool is_required
    }
    skills {
        int id PK
        string name UK
    }
    locations {
        int id PK
        string city
        string region
        string country
    }
    revoked_tokens {
        string jti PK
        datetime expires_at
    }
    applications {
        int id PK
        int job_id FK
        int candidate_id FK
        string status "applied, shortlisted, rejected or withdrawn"
        text cover_note
    }
    conversations {
        int id PK
        int job_id FK
        int candidate_id FK
        datetime last_message_at
    }
    messages {
        int id PK
        int conversation_id FK
        string sender_role "candidate or employer"
        text body
        datetime read_at "null until read"
    }
```

Skills are rows in their own table, linked through `candidate_skills` and `job_skills`, rather than a comma-separated or JSON column. That is what makes "find every job that needs any of these skills" an index lookup instead of a table scan. Three indexes carry the search:

| Index | Serves |
|---|---|
| `ix_job_skills_skill_job_required (skill_id, job_id, is_required)` | Skill to jobs, a candidate searching. Covering, so the job rows are not read to count matches. |
| `ix_candidate_skills_skill_candidate (skill_id, candidate_id)` | Skill to candidates, an employer ranking. |
| `ix_jobs_status_type_location (status, job_type, location_id)` | The non-skill filters. |

Applications and conversations are each unique per `(job_id, candidate_id)`, which also serves the lookups by job, and each has an index on `candidate_id` with its sort column for the candidate's own lists. Messages are indexed by `(conversation_id, id)`. Deleting a job or a profile removes its applications and conversations.

The composite primary keys `(job_id, skill_id)` and `(candidate_id, skill_id)` cover the opposite direction: loading one record's skills. `jobs.required_count` and `jobs.nice_count` are copied onto the job row when it is saved so the shortlist query can compute "fraction of required skills matched" without counting rows per job.

Skills and locations are reference data, so the API keeps them in a cached in-memory catalogue and the ORM does not join to them. Skill names go in and out of the API as text and are mapped to ids in one place.

Foreign keys are enforced (`PRAGMA foreign_keys=ON`), deleting a user cascades to their profile and jobs, and CHECK constraints repeat the enum and experience-range rules at the database level. The migration in `alembic/versions` and the models are compared by a test, so they cannot drift apart.

## Request flow: a candidate searches for jobs

```mermaid
sequenceDiagram
    actor C as Candidate
    participant W as Web app
    participant A as API
    participant K as Cache
    participant D as SQLite

    C->>W: choose filters, press Search
    W->>A: GET /api/v1/jobs/search?skills=...&page=1 (Bearer token)
    A->>A: security headers, body cap, CORS
    A->>D: one query: token not revoked, user exists, read role
    A->>A: role must be candidate, per-user rate limit
    A->>K: results for (user, skills, filters)?
    alt cache hit (within 60 s)
        K-->>A: ranked list
    else miss
        A->>D: shortlist: jobs sharing a required skill, best 1,001 by SQL score
        A->>D: load the shortlisted jobs and their skills (2 queries)
        A->>A: score each job in Python, sort, build explanations later
        A->>K: store ranked list
    end
    A->>A: slice the requested page, write reasons for those rows only
    A-->>W: JSON page: items with score, reasons, missing skills
    W-->>C: list with score bars and "Why this score"
```

Points worth noticing:

- The role is read from the database row on every request, not from the token, so demoting or deleting a user takes effect immediately.
- Authentication, the user lookup and the revocation check are one query.
- The SQL shortlist orders by the same weighted score the Python code produces, so cutting it at 1,000 keeps the true top 1,000. [MATCHING.md](MATCHING.md) explains this and the test that proves it.
- Reasons are written only for the ten or twenty rows on the page.
- Employers ranking candidates for a job follow the same path in the other direction, after checking that the job belongs to them.

## Request flow: writes

Creating, editing, closing or deleting a job, and saving or deleting a profile, commit and then clear cached rankings by key prefix:

| Write | Cache entries dropped |
|---|---|
| Any job change | every candidate's cached job search, and that job's cached candidate ranking |
| Profile saved or deleted | that candidate's cached job searches, and all cached candidate rankings |

The cache lives inside one server process. With a single worker (the deployed setup) a change shows up in the next request. With several workers, each has its own cache and only the worker that handled the write is cleared, so the others can serve results up to the cache lifetime (60 seconds) old. That trade-off is discussed in [PERFORMANCE.md](PERFORMANCE.md#the-cache).

## Applications and messages

Neither is cached: they change at any moment and the volumes are small. An employer's applicant list scores the newest 1,000 applications with the same pure scoring function as the ranking. The inbox is one query whatever its length. The web app has no push channel: an open conversation reloads every 15 seconds and the unread count once a minute, only while the tab is visible.

## Frontend

```mermaid
flowchart TD
    main["main.jsx"] --> Gate["ServerGate<br/>polls /health, shows 'waking up'"]
    Gate --> Router["BrowserRouter"] --> Auth["AuthProvider<br/>token in sessionStorage"]
    Auth --> App["App routes"]
    App --> Protected["ProtectedRoute (requiredRole)"]
    Protected --> Pages["pages/*"]
    Pages --> Hooks["hooks/useAsync"] --> Client["api/client.js<br/>timeout, error mapping, 401 handler"]
```

- `ServerGate` calls `/health` before rendering anything, retrying with a short delay, because the free host sleeps. It shows a plain message after a few seconds.
- `useAsync` ignores responses from superseded requests, so typing quickly or paging cannot show stale data.
- Search filters live in the URL query string, so a search can be bookmarked and the back button works.
- A 401 from the API clears the session and sends the user to the sign-in page with a message.

## Deployment shape

```mermaid
flowchart LR
    U[Users] --> V["Vercel<br/>static files + CSP headers"]
    U --> RD["Render web service<br/>Docker, one process"]
    RD --> Disk["Ephemeral disk<br/>/data/hireshelf.db"]
    Img["Image contains data/demo.db,<br/>generated at build time"] -. "copied at start if no database exists" .-> Disk
```

On start the container runs `python -m scripts.prepare_db`, which copies the dataset built into the image into place when the file is missing and then applies migrations, and only then starts the server. See [DEPLOYMENT.md](DEPLOYMENT.md).
