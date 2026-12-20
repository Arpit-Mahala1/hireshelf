# API

Base path: `/api/v1`. All bodies are JSON. The server generates an OpenAPI description, which is the authoritative reference for field types: open `/docs` on a running server (for example http://localhost:8000/docs) or fetch `/openapi.json`. This page explains the behaviour that the schema cannot: who may call what, what the errors look like, and how searching and paging work.

## Conventions

**Authentication.** Sign in or register to get an `access_token`, then send it as `Authorization: Bearer <token>`. Tokens expire after 60 minutes by default and stop working after `POST /auth/logout`.

**Roles.** Each account is a `candidate` or an `employer`. An endpoint for the other role returns `403`.

**Not found instead of forbidden.** Asking for an employer's job that you do not own returns `404`, exactly like asking for a job that does not exist, so ids cannot be probed to learn what exists.

**Errors** all share one shape. The message is written for people; the code is stable for programs.

```json
{
  "error": {
    "code": "validation_error",
    "message": "Some fields need fixing.",
    "fields": [{ "field": "email", "message": "value is not a valid email address" }]
  }
}
```

| Status | `code` | When |
|---|---|---|
| 401 | `unauthorized` | Missing, malformed, expired or revoked token; wrong email or password. |
| 403 | `forbidden` | Signed in, but the endpoint is for the other role. |
| 404 | `not_found` | No such resource, or it is not yours. |
| 404 | `profile_required` | A candidate action that needs a profile, before one exists. |
| 405 | `method_not_allowed` | Wrong HTTP method. |
| 409 | `conflict` | Email already registered; already applied; the application can no longer change. |
| 413 | `payload_too_large` | Request body over 100 KB. |
| 422 | `validation_error` | Invalid input. `fields` names each problem. Input values are never echoed back. |
| 429 | `rate_limited` | Too many requests or a locked account. Check the `Retry-After` header (seconds). |
| 500 | `server_error` | A generic message. Details go to the server log only. |

**Pagination.** List endpoints take `page` (from 1) and `page_size` (1 to 50, default 20) and return:

```json
{ "items": [], "page": 1, "page_size": 20, "total": 134, "total_pages": 7, "truncated": false }
```

`truncated` is `true` when more than 1,000 rows matched a search. Only the best 1,000 are ranked, so `total` is capped at 1,000. See [MATCHING.md](MATCHING.md).

**A match** appears on every search result:

```json
{
  "score": 74,
  "summary": "Score 74: 2/3 required skills, experience is outside the range.",
  "reasons": [
    "Matched 2 of 3 required skills: Python, SQL.",
    "Missing: Django.",
    "Matched 1 of 2 nice-to-have skills.",
    "Experience is 0.5 years below the 1-3 years the job asks for.",
    "The job is in one of the preferred locations.",
    "Job type (job) matches the preference."
  ],
  "components": [
    { "key": "required_skills", "label": "Required skills", "weight": 55.0, "fit": 0.667, "points": 36.7 }
  ],
  "matched_required": ["Python", "SQL"],
  "missing_required": ["Django"],
  "matched_nice": ["Docker"],
  "extra_skills": ["React"]
}
```

`components` lists every component with its weight, fit (0 to 1) and points. Weights add to 100 and points add to the score (before rounding).

**Limits.** Request bodies are capped at 100 KB. Passwords are 10 to 128 characters. Skills come from a fixed list (`GET /skills`) and are sent by name; unknown names are rejected. Other length limits are in the OpenAPI schema.

**Rate limits** (per minute, defaults): sign in and register 10 per client IP; job search and candidate ranking 60 per user; applying and sending messages 20 per user. An account locks for 15 minutes after 8 wrong passwords.

## Health

| Method and path | Description |
|---|---|
| `GET /health` | `{"status": "ok"}`. Not under `/api/v1`, no authentication. Used by the host and by the web app to detect a sleeping server. |

## Authentication

| Method and path | Role | Description |
|---|---|---|
| `POST /auth/register` | none | Body `{email, password, role}`. Creates the account and signs in. `201` with the token. `409` if the email exists. |
| `POST /auth/login` | none | Body `{email, password}`. `200` with the token, or `401` with the same message whichever part was wrong. |
| `POST /auth/logout` | any | Revokes the current token. `204`. |
| `GET /auth/me` | any | The signed-in user: `{id, email, role, created_at}`. |

The token response:

```json
{
  "access_token": "eyJ...",
  "token_type": "bearer",
  "expires_in": 3600,
  "user": { "id": 7, "email": "asha@example.com", "role": "candidate", "created_at": "2026-01-01T00:00:00Z" }
}
```

```bash
curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"demo.candidate@example.com","password":"demo-candidate-2026"}'
```

## Reference data

Available to any signed-in user.

| Method and path | Description |
|---|---|
| `GET /skills?q=&limit=` | Skills as `{id, name, category}`, filtered by a name fragment. Returns the whole list by default; `limit` up to 2000. |
| `GET /locations?q=&limit=` | Cities as `{id, label, country}`. `limit` up to 100. |

## Candidate profile (role: candidate)

One profile per candidate.

| Method and path | Description |
|---|---|
| `GET /candidates/me` | The profile, or `404 profile_required`. |
| `PUT /candidates/me` | Creates the profile or replaces it. Body below. |
| `PATCH /candidates/me` | Changes only the fields sent. |
| `DELETE /candidates/me` | Deletes the profile. `204`. |

```json
{
  "full_name": "Asha Verma",
  "total_experience_years": 1.5,
  "job_type_pref": "either",
  "skills": [{ "name": "Python", "years": 1 }, { "name": "SQL" }],
  "location_ids": [12, 40]
}
```

`job_type_pref` is `job`, `internship` or `either`. At most 50 skills and 10 locations, without repeats. `years` on a skill is optional.

## Jobs

| Method and path | Role | Description |
|---|---|---|
| `GET /jobs/search` | candidate | Open jobs ranked for the caller. See below. |
| `GET /jobs/{id}` | any | One job. Candidates with a profile also get their `match`, and their `application` if they have applied. Closed jobs are visible to their owner only. |
| `GET /jobs/mine` | employer | The caller's own jobs, open and closed, newest first. |
| `POST /jobs` | employer | Create a job. `201`. |
| `PATCH /jobs/{id}` | employer | Change fields of an own job; the result is validated as a whole. |
| `POST /jobs/{id}/close` | employer | Mark an own job closed. It stops appearing in searches. |
| `DELETE /jobs/{id}` | employer | Delete an own job. `204`. |
| `GET /jobs/{id}/candidates` | employer | Candidates ranked for an own job. |
| `POST /jobs/{id}/applications` | candidate | Apply. See below. |
| `GET /jobs/{id}/applications` | employer | Applicants to an own job, best match first. |
| `POST /jobs/{id}/candidates/{candidate_id}/messages` | employer | Contact a candidate. |

Creating a job:

```json
{
  "title": "Junior Backend Developer",
  "company": "Northwind Labs",
  "description": "At least twenty characters describing the role.",
  "required_skills": ["Python", "SQL"],
  "nice_skills": ["Docker"],
  "min_exp": 0,
  "max_exp": 2,
  "location_id": 12,
  "job_type": "job",
  "is_remote": false
}
```

Rules: 1 to 30 required skills; a skill cannot be both required and nice to have; `max_exp` is at least `min_exp`; `location_id` is required unless `is_remote` is true.

### Searching jobs

`GET /jobs/search` query parameters, all optional:

| Parameter | Meaning |
|---|---|
| `skills` | Repeat per skill, up to 20: `?skills=Python&skills=SQL`. If omitted, the skills on the caller's profile are used. |
| `job_type` | `job` or `internship`. |
| `location_id` | Only jobs in that city. |
| `remote` | `true` for remote jobs only. |
| `experience` | Years. Only jobs whose range includes this. |
| `page`, `page_size` | As above. |

A candidate without a profile gets `404 profile_required`. A search with no skills and an empty profile gets `422`.

```bash
curl -s "http://localhost:8000/api/v1/jobs/search?skills=Python&skills=SQL&job_type=internship&page_size=5" \
  -H "Authorization: Bearer $TOKEN"
```

Each item is `{ "job": {...}, "match": {...} }`.

### Ranked candidates

`GET /jobs/{id}/candidates` returns items shaped `{ "candidate": {...}, "match": {...} }`. A candidate is shown as `id`, `full_name`, `total_experience_years`, `job_type_pref`, `skills` (with years) and `locations`. **Email addresses and other contact data are never included.**

## Applications

| Method and path | Role | Description |
|---|---|---|
| `POST /jobs/{id}/applications` | candidate | Body `{cover_note?}` (up to 2,000 characters). `201`. `409` if already applied, `404` if the job is closed, `422` without a profile. |
| `GET /applications/mine` | candidate | The caller's applications, newest first. |
| `POST /applications/{id}/withdraw` | candidate | Withdraw an own application. |
| `PATCH /applications/{id}` | employer | Body `{status}`: `shortlisted` or `rejected`, for an own job. |
| `GET /jobs/{id}/applications` | employer | Items with the candidate, their `match`, the note and the status. |

Status moves from `applied` to `shortlisted` or `rejected` (the employer's choice, which can be changed), or to `withdrawn` (the candidate's). A withdrawn application can be sent again. A rejected one cannot be withdrawn, so the decision cannot be reset. Withdrawn applications are left out of the employer's list.

## Messages

| Method and path | Role | Description |
|---|---|---|
| `POST /jobs/{id}/candidates/{candidate_id}/messages` | employer | Body `{body}` (1 to 2,000 characters). Starts the conversation, or adds to it. `201` with `conversation_id`. |
| `GET /conversations` | any | The caller's conversations, most recent first, with a preview and unread count. |
| `GET /conversations/unread-count` | any | `{"unread": n}`. |
| `GET /conversations/{id}` | participant | The last 200 messages. `mine` marks the caller's own. |
| `POST /conversations/{id}/messages` | participant | Reply. |
| `POST /conversations/{id}/read` | participant | Mark the other side's messages read. `204`. |

Only an employer can start a conversation, and only with a candidate who applied to that job or has at least one of its required skills. New conversations cannot be started on a closed job; existing ones carry on. Anyone outside a conversation gets `404`.

## Versioning

The `/api/v1` prefix is there so a breaking change can ship as `/api/v2` next to it. Within a version, fields may be added but not removed or renamed.
