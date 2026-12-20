## Dataset

100,001 candidates, 10,006 jobs, shortlist size 1,000.

## Query plans

Candidates for a job (employer ranking):

```text
CO-ROUTINE matches
SEARCH job_skills USING INDEX sqlite_autoindex_job_skills_1 (job_id=?)
SEARCH candidate_skills USING COVERING INDEX ix_candidate_skills_skill_candidate (skill_id=?)
USE TEMP B-TREE FOR GROUP BY
SCAN matches
SEARCH candidate_profiles USING INTEGER PRIMARY KEY (rowid=?)
USE TEMP B-TREE FOR ORDER BY
```

Jobs for a candidate (job search):

```text
SEARCH job_skills USING COVERING INDEX ix_job_skills_skill_job_required (skill_id=?)
SEARCH jobs USING INTEGER PRIMARY KEY (rowid=?)
USE TEMP B-TREE FOR GROUP BY
USE TEMP B-TREE FOR ORDER BY
```

## Timings (25 random inputs each, milliseconds)

| Operation | p50 | p95 | max |
|---|---|---|---|
| Candidates for a job: shortlist query | 139.2 | 226.5 | 279.9 |
| Candidates for a job: full ranking (shortlist, load, score) | 206.5 | 333.7 | 349.6 |
| Jobs for a candidate: shortlist query | 17.7 | 32.1 | 40.0 |
| Jobs for a candidate: full ranking (shortlist, load, score) | 94.1 | 137.2 | 147.1 |

## Before and after

| Approach (candidates for one job) | Time |
|---|---|
| Score every candidate in Python (no shortlist), median of 3 | 5,728 ms |
| SQL shortlist, then score the shortlist (p50) | 206.5 ms |
| Shortlist query with the inverted index dropped (p50 of 5) | 394.9 ms |
| Shortlist query with the inverted index (p50) | 139.2 ms |

Plan without the index:

```text
CO-ROUTINE matches
SCAN candidate_skills USING COVERING INDEX sqlite_autoindex_candidate_skills_1
BLOOM FILTER ON job_skills (skill_id=? AND job_id=?)
SEARCH job_skills USING INDEX ix_job_skills_skill_job_required (skill_id=? AND job_id=?)
SCAN matches
SEARCH candidate_profiles USING INTEGER PRIMARY KEY (rowid=?)
USE TEMP B-TREE FOR ORDER BY
```
