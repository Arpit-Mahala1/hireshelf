# Performance

Target: 100,000 candidates and 10,000 jobs, with search and ranking that stay fast. Everything below was measured on the dataset produced by `scripts/seed.py`, with the commands in the README, and the raw outputs are kept in [docs/benchmarks](benchmarks).

## Setup

| | |
|---|---|
| Dataset | 100,001 candidates, 10,006 jobs, 897,374 candidate-skill rows, 54,624 job-skill rows, 1,207 skills, 107 cities. 78 MB SQLite file. |
| Data shape | 41 role archetypes (backend developer, data analyst, designer...). Skills cluster the way real ones do instead of being uniform random, which matters because uniform data makes every skill equally rare and flatters any index. |
| Machine | Windows 11 laptop, Intel i5-13500HX (14 cores, 20 threads), 15.7 GB RAM. |
| Server | `uvicorn --workers 4`, SQLite in WAL mode, default settings except rate limits raised for the load test. |
| Load generator | Locust on the same machine, so the server and the generator compete for CPU. Numbers on separate machines would be better, not worse. |

These are one developer's laptop numbers, not a capacity guarantee. Timings vary a lot between runs on this machine, sometimes by a factor of three, so ranges are given.

## How a search is answered

1. A **SQL shortlist** finds rows that share a required skill using the skill index, computes the match score in SQL and keeps the top 1,001.
2. Only those rows are loaded and **scored in Python**, which also builds the breakdown.
3. Reasons are written for the requested page only.

Why the shortlist gives the same answer as scoring everything is covered in [MATCHING.md](MATCHING.md#why-the-shortlist-is-exact-not-approximate).

## Query plans

From `EXPLAIN QUERY PLAN`, produced by `python -m scripts.benchmark`.

**Employer ranking candidates for a job** (the heavier direction, because a popular skill like SQL belongs to tens of thousands of candidates):

```text
CO-ROUTINE matches
SEARCH job_skills USING INDEX sqlite_autoindex_job_skills_1 (job_id=?)
SEARCH candidate_skills USING COVERING INDEX ix_candidate_skills_skill_candidate (skill_id=?)
USE TEMP B-TREE FOR GROUP BY
SCAN matches
SEARCH candidate_profiles USING INTEGER PRIMARY KEY (rowid=?)
USE TEMP B-TREE FOR ORDER BY
```

It reads the job's few skills, looks each one up in the skill-to-candidate index without touching the table (covering), and groups per candidate. Only after grouping does it join `candidate_profiles`, once per candidate instead of once per (candidate, skill) pair. That reordering was the largest single improvement to this query.

**Candidate searching jobs:**

```text
SEARCH job_skills USING COVERING INDEX ix_job_skills_skill_job_required (skill_id=?)
SEARCH jobs USING INTEGER PRIMARY KEY (rowid=?)
USE TEMP B-TREE FOR GROUP BY
USE TEMP B-TREE FOR ORDER BY
```

Both plans begin with an index search on skills. A test asserts this, so a later change that makes either one start with a table scan fails the build.

## Timings

25 random jobs and 25 random candidates per run, in milliseconds. Three runs on the current dataset:

| Operation | p50 | p95 |
|---|---|---|
| Candidates for a job: shortlist query | 123 to 219 | 227 to 452 |
| Candidates for a job: full ranking (shortlist, load, score) | 122 to 353 | 334 to 537 |
| Jobs for a candidate: shortlist query | 10 to 34 | 16 to 58 |
| Jobs for a candidate: full ranking | 41 to 144 | 60 to 210 |

A repeat of either within the cache lifetime, which is what paging through results produces, skips the shortlist and the scoring entirely; see [the cache](#the-cache).

### Before and after

| Approach, one job against 100,000 candidates | Time |
|---|---|
| Load and score every candidate in Python, no shortlist (median of 3) | 5,290 to 8,287 ms |
| SQL shortlist, then score the shortlist (p50) | 122 to 353 ms |

The shortlist is roughly 23 to 43 times faster than brute force, and the SQL score is exact, so the result is identical.

Two further comparisons:

- **Aggregate before joining.** The first version of the candidate shortlist joined the profile table once per (candidate, skill) pair. Grouping first and joining after, measured during development on an earlier dataset, cut individual heavy jobs by roughly 30 to 65 percent (examples: 623 to 402 ms, 559 to 304 ms, 286 to 162 ms, 57 to 20 ms).
- **The skill index.** The same shortlist query with `ix_candidate_skills_skill_candidate` dropped took 395 to 463 ms (p50 of 5) instead of 123 to 139 ms in two runs. In the third it was not slower (135 ms against 219 ms), so treat a single comparison with caution. Without the index the plan is `SCAN candidate_skills USING COVERING INDEX sqlite_autoindex_candidate_skills_1`, which reads all 897,374 rows. The benefit grows with the table: a scan costs in proportion to the whole table, an index lookup in proportion to the rows that match.

Plan without the index, for reference:

```text
CO-ROUTINE matches
SCAN candidate_skills USING COVERING INDEX sqlite_autoindex_candidate_skills_1
BLOOM FILTER ON job_skills (skill_id=? AND job_id=?)
SEARCH job_skills USING INDEX ix_job_skills_skill_job_required (skill_id=? AND job_id=?)
SCAN matches
SEARCH candidate_profiles USING INTEGER PRIMARY KEY (rowid=?)
USE TEMP B-TREE FOR ORDER BY
```

### No N+1 queries

A test (`tests/integration/test_query_counts.py`) counts SQL statements per endpoint and checks the count does not grow with the page size or the number of rows returned. Current budgets, measured and then fixed as limits:

| Endpoint | Queries |
|---|---|
| Job search (uncached) | 7 |
| Ranked candidates (uncached) | 7 |
| Job detail | 6 |
| My jobs | 4 |
| My profile | 4 |
| Skill list | 1 |

A repeated search is served from the cache with exactly 4 queries, and the test asserts none of them touches `job_skills`.

## Load test

[`backend/locustfile.py`](../backend/locustfile.py), run against a **local** server and the full dataset. 50 seeded accounts sign in once and keep their token. Candidates (80% of users) search with their profile skills or with filters, open job pages and view their profile. Employers (20%) list their jobs and rank candidates, the most expensive call. Rate limits were raised for the run, since they exist to block this kind of traffic.

![Locust statistics for a 50-user run](screenshots/load-test.png)

| Run | Users | Think time | Requests | Failures | Requests/s | p50 | p95 | p99 |
|---|---|---|---|---|---|---|---|---|
| A | 50 | 0.5 to 2 s | 3,327 | 0 | 37.5 | 20 ms | 320 ms | 610 ms |
| B | 100 | 0.5 to 2 s | 8,148 | 0 | 68.4 | 25 ms | 1,200 ms | 2,700 ms |
| C | 50 | none | 16,648 | 0 | 187.4 | 58 ms | 1,200 ms | 4,400 ms |

These runs were made on the earlier dataset (353 skills, 770,527 candidate-skill rows) and have not been repeated since the skill list grew.

All aggregated across endpoints. Per endpoint, run A (50 users, 90 seconds):

| Endpoint | Requests | p50 | p95 | p99 |
|---|---|---|---|---|
| GET /jobs/search | 1,725 | 24 ms | 220 ms | 570 ms |
| GET /jobs/{id}/candidates | 474 | 25 ms | 430 ms | 800 ms |
| GET /jobs/{id} | 522 | 15 ms | 46 ms | 200 ms |
| GET /jobs/mine | 186 | 13 ms | 69 ms | 380 ms |
| GET /candidates/me | 184 | 13 ms | 140 ms | 360 ms |
| GET /skills | 186 | 9 ms | 64 ms | 440 ms |
| POST /auth/login | 50 | 530 ms | 630 ms | 637 ms |

Per-endpoint tables for runs B and C are in the CSV files in [benchmarks](benchmarks).

How to read this:

- **No errors in any run**, including the no-think-time run that keeps all workers busy.
- **Login is slow on purpose.** About half a second is the cost of Argon2id, which is what makes stolen password hashes expensive to crack. It happens once per session.
- **Medians stay low while the tail grows with load.** At 100 users, or 50 users with no pauses, the 95th percentile climbs past a second. The expensive requests are uncached candidate rankings (150 to 400 ms of CPU each, see above); when several land at once on four workers they queue. The median is dominated by cheap or cached requests.
- **Where the limit is.** Run C is the closest thing to a saturation test: roughly 190 requests per second sustained, mostly cheap reads, with the ranking calls pushing the tail. A deployment on a free-tier single shared CPU will be well below that. That is fine for a demo and says nothing about production capacity.
- The run shares a machine with its own load generator, which lowers the numbers.

Do not run the load test against the deployed demo. It is a shared free service, the rate limits will (correctly) block it, and the result would measure the host's throttling instead of the code.

## The live demo

The deployed API runs the full 100,000 / 10,000 dataset on Render's free instance (0.1 CPU, 512 MB). These are estimates, not measurements on Render: CPU time per uncached request was measured on the development laptop, then multiplied by ten. Expect the real figures to be somewhat worse.

| Request | CPU time on the laptop | Estimate at 0.1 CPU |
|---|---|---|
| Sign in | 180 to 318 ms | about 1.8 to 3.2 s |
| Job search, demo candidate | 98 to 130 ms | about 1.0 to 1.3 s |
| Rank candidates, the six demo jobs | 122 to 316 ms | about 1.2 to 3.2 s |

The server peaked at 170 MB of memory. Requests that arrive together share that tenth of a CPU and queue behind each other.

## Applications and messages

These requests were added after the measurements above and were not part of the load test. On a freshly seeded 100,000 / 10,000 database, one request at a time on a laptop, listing applicants, both inboxes, my applications and the unread count each took under 10 ms. The new tables held only a few rows, so this says nothing about a large message history.

## The cache

Ranked results are kept in a small in-process cache (`app/core/cache.py`):

- key: user and search parameters for a job search, job id for a candidate ranking;
- lifetime: 60 seconds (`CACHE_TTL_SECONDS`);
- capacity: 512 entries, oldest evicted first;
- the skill and city catalogue is cached for 10 minutes and shared by every request.

What it buys: paging through ten pages of results costs one shortlist query instead of ten, and an employer reopening a job's candidates does not re-run the heaviest query.

What it costs:

- **Staleness.** A write clears the affected entries in the process that handled it. With one worker the next read is fresh. With several workers, others may serve an older result for up to 60 seconds. Rankings do not need to be real-time, but it is a real inconsistency.
- **Memory.** An entry holds up to 1,000 scored rows, so 512 entries could hold on the order of half a million rows. That is bounded but not small; lower `cache_max_entries` on a small instance.
- **Cold starts.** The cache is empty after every restart, which on the free host is also when the database is reinstalled.
- **No sharing between processes or machines.**

A shared cache such as Redis fixes the last two and the staleness problem, at the price of another service to run. It was not worth adding for one process.

## SQLite: what it is good for, and where it stops

Good fit here: the workload is mostly reads, the data fits on one disk, deployment is one file, and WAL mode lets readers proceed while a write happens. 100,000 candidates is well inside what SQLite handles.

Limits to know about:

- **One writer at a time.** WAL allows many readers and one writer. Registrations and profile edits queue behind each other. Fine for the modest write rate of a job board, not for heavy concurrent writing.
- **One machine.** The file cannot be shared by several servers, so you cannot scale out horizontally, and a free host's disk can disappear (the demo reinstalls its built-in dataset on every start; see [DEPLOYMENT.md](DEPLOYMENT.md)).
- **Ranking is CPU work in Python.** Each uncached ranking costs 150 to 400 ms of one core. Throughput scales with cores, not with the database.
- **No text search.** Skills are matched exactly. Free-text job descriptions are stored but not searched.
- **Row counts.** The shortlist does work in proportion to how many rows share a skill. At 100,000 candidates the busiest skills touch a large share of them. At 10 million, the same plan would take seconds.

What would change in production, in the order I would do it:

1. **PostgreSQL** with the same schema. The tables, constraints and indexes carry over unchanged, concurrent writes stop being a bottleneck, and replicas give read scaling. The SQL in `shortlists.py` and `sql_score.py` is plain SQL and would need only small dialect changes.
2. **Redis** for the cache and the rate limiter, so multiple application instances share them.
3. **Precompute and store matches** in a background job when a profile or job changes, so a search reads a ready list instead of ranking on demand.
4. **A search engine** (OpenSearch, or Postgres with `pg_trgm`/vector search) if free-text matching or millions of rows become requirements.
