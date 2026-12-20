# Decisions

Short records of the choices that shaped the project, in the order a reader is likely to ask about them. Each has the context, the decision, and what it costs. Status is *accepted* for all of them.

## 1. SQLite as the only datastore

**Context.** The target is 100,000 candidates and 10,000 jobs, deployed on free hosting.
**Decision.** One SQLite file in WAL mode with foreign keys on. No separate database server, cache server or search engine.
**Why.** At this size the workload is read-heavy and fits on one disk. SQLite adds no network hop, no service to run, and makes the demo database a single file that can be committed.
**Cost.** One writer at a time, one machine, no horizontal scaling, no text search. [PERFORMANCE.md](PERFORMANCE.md) says where it stops and what replaces it (PostgreSQL first). The schema, constraints and indexes are plain SQL and carry over.

## 2. Skills in their own tables, indexed in both directions

**Decision.** `skills` is a table; `candidate_skills` and `job_skills` link it, with a composite index starting at `skill_id` on each side.
**Why.** "Which jobs need any of these skills" and "which candidates have any of these" become index lookups. A JSON or comma-separated column would force a scan of every row.
**Cost.** More tables and joins, and skills must come from a fixed list. A skill that is not on the list cannot be entered.

## 3. Shortlist in SQL, score in Python, with the SQL doing the same arithmetic

**Context.** Scoring every candidate for a job in Python takes about 7 seconds at 100,000 candidates.
**Decision.** SQL finds candidates sharing a required skill, computes the *same* weighted score, and keeps the best 1,001. Python then loads only those rows, scores them with the readable scoring function, and explains the requested page.
**Why.** A first version shortlisted by skill overlap only. That can drop a candidate who would rank first once experience and location count, so the result depends on the shortlist heuristic. Repeating the exact formula in SQL, including rounding and tie-breaks, makes the cut lossless, and a test compares it with brute force.
**Cost.** The formula exists twice (`scoring.py` and `sql_score.py`) and must change together. Tests that compare them row by row make drift fail the build. Only the top 1,000 per search can be paged.

## 4. Only people who share a required skill are listed

**Decision.** A job appears for a candidate, and a candidate for a job, only if they share at least one required skill.
**Why.** Without it the lists would contain people who cannot do the job and the database could not use the skill index. See [MATCHING.md](MATCHING.md#who-appears-in-the-results-at-all).
**Cost.** A candidate with strong location and experience fit but no required skill is invisible by design.

## 5. Weights and curves in one file

**Decision.** 55/10/15/10/10 for required skills, nice-to-have skills, experience, location and job type, all in `weights.py`, along with the experience tolerances. When a job lists no nice-to-have skills, its 10 points are dropped and the rest rescaled.
**Why.** Skills are most of what a role asks for; the remaining components are softer signals. Changing the balance should be a one-line edit with no hunting.
**Cost.** The numbers are judgement, not learned from outcomes.

## 6. 404 instead of 403 for other people's resources

**Decision.** A job that exists but belongs to another employer returns the same 404 as a job that does not exist.
**Why.** It stops callers from learning which ids exist.
**Cost.** The client cannot tell "not yours" from "deleted".

## 7. Employers do not see candidate emails

**Decision.** The employer's candidate view contains name, experience, skills and locations only.
**Why.** Contact data is the most sensitive thing on a profile, and nothing in the requirements needs it.
**Cost.** Employers can only reach candidates through messages inside the app (decision 17).

## 8. Role and revocation read from the database on every request

**Decision.** The JWT carries `sub`, `role`, `jti`, `iat` and `exp`. The server does not use the role claim: the role comes from the user row. Logout stores the `jti` in a table, and one query checks both the user and the revocation.
**Why.** A forged or outdated role claim is worthless, and logout is real instead of cosmetic.
**Cost.** A database read per authenticated request, which is cheap with a primary-key lookup. Tokens are not usable without the database.

## 9. Token in `sessionStorage`, strict CSP

**Decision.** The browser keeps the access token in `sessionStorage` (plus memory). Vercel serves a CSP with no inline script and no `unsafe-eval`.
**Why and cost.** An `HttpOnly` cookie resists XSS better but brings CSRF defences and cross-domain cookie problems on a Vercel plus Render deployment. Memory-only forces a sign-in on every refresh. The full comparison and the risk that remains are in [SECURITY.md](SECURITY.md#where-the-token-lives).

## 10. In-process cache and rate limiter

**Decision.** A TTL cache with an entry cap, and a sliding-window rate limiter, both in process memory.
**Why.** One process is all the deployment has. Paging through results should not repeat the shortlist query. No Redis to run.
**Cost.** State is lost on restart, is per worker, and can be up to 60 seconds stale across workers. The limiter is exact only with one process. See [PERFORMANCE.md](PERFORMANCE.md#the-cache) and [SECURITY.md](SECURITY.md#what-is-not-covered).

## 11. Client IP from `X-Forwarded-For`, counted from the right

**Decision.** The header is used only when `TRUSTED_PROXY_COUNT` is above 0, and then the n-th entry from the right is the client.
**Why.** Behind Render's proxy every connection otherwise appears to come from the proxy, so one limit would be shared by all users. Taking the entry the trusted proxy appended means a client cannot invent its own address by sending the header itself.
**Cost.** The number must match the real proxy chain. It is the first thing to check after deploying ([DEPLOYMENT.md](DEPLOYMENT.md#check-trusted_proxy_count)).

## 12. The demo dataset is generated at image build time

**Context.** Render's free disk is wiped on every restart and spin-down, so a database created at runtime is gone.
**Decision.** The Dockerfile runs the seed script (100,000 candidates, 10,000 jobs) while the image is built. On start, if no database file exists, `scripts/prepare_db.py` copies that file into place and runs migrations. A 1.7 MB database with 2,000 candidates and 500 jobs stays committed for local runs without Docker. Only two demo accounts have real password hashes.
**Why.** The live site shows the target scale, nothing is seeded on boot, and the roughly 80 MB file never enters Git. The seed uses a fixed random seed, so every build produces the same data.
**Cost.** Builds take longer. The free instance has 0.1 CPU, so sign-in, search and ranking are slow there ([PERFORMANCE.md](PERFORMANCE.md#the-live-demo)). Anything registered on the live site disappears on restart.

## 13. Unusable password hashes for generated users

**Decision.** Generated candidates and employers get a hash value (`!`) that no password can match.
**Why.** Hashing 110,000 passwords with Argon2 would make seeding take far longer, and nobody needs to log in as them.

## 14. Locust for load testing

**Decision.** A Python Locust scenario in the repository, run against a local server only.
**Why.** It is the same language as the backend, scenarios are code, and it reports percentiles and request rates per endpoint. Alternatives such as k6 are equally capable.
**Cost.** The generator shares the machine with the server, which lowers the numbers.

## 15. Plain CSS with design tokens, no component library

**Decision.** Hand-written CSS with a small set of variables (one green accent, a warm off-white background, near-black text, system fonts).
**Why.** The interface is a few forms, lists and tables. A framework would add weight and a default look. Semantic HTML and native elements (`<details>` for "Why this score", real tables and form controls) give keyboard and screen-reader behaviour for free.

## 16. Uptime pings: not used

**Decision.** No keep-alive monitor is configured, and none is recommended by default.
**Why.** Render's free web services spin down after 15 minutes without traffic, and a ping every few minutes would keep one awake. Render's pages do not endorse that, and its staff have discouraged it in community threads. A running free service also uses its monthly free instance hours. A ping would not save data either: restarts and redeploys still reset the disk. The front end instead shows a "server is waking up" message and retries `/health` until the server answers.
**If wanted.** Check Render's current terms first, then point a monitor at `/health` at an interval under 15 minutes.

## 17. Messages inside the app, not email

**Decision.** Employers contact candidates through messages stored in the app. Candidates see them when signed in and reply there.
**Why.** It keeps email addresses private (decision 7), needs no email provider, key or verified domain, and works on the free hosting.
**Cost.** Nobody is notified outside the app, so a candidate who does not sign in never sees the message. Email notifications would be the next step, and need verified addresses first.

## 18. Polling, not WebSockets

**Decision.** An open conversation reloads every 15 seconds and the unread count once a minute, while the tab is visible.
**Why.** It is a few lines on top of the existing API and works through any proxy. A free instance that sleeps cannot hold connections open anyway.
**Cost.** A reply can take up to 15 seconds to appear, and idle open tabs still make requests.

## 19. Only employers start conversations

**Decision.** A candidate can apply with a note and reply to messages, but cannot open a conversation. An employer can open one only with an applicant or a candidate who has a required skill of the job.
**Why.** It limits unwanted messages in both directions without needing moderation tools.
**Cost.** A candidate cannot ask a question before applying, beyond the note.
