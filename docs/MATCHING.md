# Matching

A match is a job paired with a candidate. Its score is a whole number from 0 to 100, and the API returns the score together with the numbers and sentences behind it. Nothing is hidden in the ranking: the page that shows "82" can also show where each of the 82 points came from.

All tunable numbers are in one file, [`backend/app/services/matching/weights.py`](../backend/app/services/matching/weights.py). The scoring itself is a pure function in `scoring.py`, with no database access.

## The score

| Component | Weight | Fit (0 to 1) |
|---|---|---|
| Required skills | 55 | matched required skills ÷ required skills |
| Nice-to-have skills | 10 | matched nice-to-have skills ÷ nice-to-have skills |
| Experience | 15 | see below |
| Location | 10 | see below |
| Job type | 10 | 1 if the candidate prefers `either` or the job's type, otherwise 0 |

```text
score = round( 100 × Σ(weight × fit) ÷ Σ(weight of the components that apply) )
```

Skills are compared by identity, not by text, so "Python" and "python" are the same skill and no fuzzy matching is involved. Years of experience per skill are stored and shown to employers, but they do not change the score. Total experience does (below).

### Why these weights

Skills carry 65 of 100 points because they are what a job is actually asking for; required skills dominate because a candidate who lacks them cannot do the job on day one. Experience is 15 because it is a softer signal than skills and an experience range is a statement about seniority, not a hard rule. Location and type are 10 each: a mismatch matters, but a strong skills match should still surface.

Changing a weight is a one-line edit. The numbers on this page use the defaults.

### When a job has no nice-to-have skills

The nice-to-have component does not apply, so its 10 points are removed and the other four components are rescaled to fill 100 (their weights are divided by 90 and multiplied by 100). Without this, a job with no nice-to-have list could never score above 90, which would unfairly sink every such job below those that happen to have one.

### Experience fit

The job gives a range, `min_exp` to `max_exp` years.

- Inside the range: 1.0.
- Below the minimum: falls in a straight line from 1.0 to 0.0 over 3 years. One year short scores 0.67.
- Above the maximum: falls in a straight line from 1.0 to a floor of 0.5 over 5 years, and stays at 0.5. An over-qualified candidate is a weaker fit, not a disqualified one.

For a job asking 1 to 3 years:

| Candidate has | Fit |
|---|---|
| 0 years | 0.67 |
| 0.5 years | 0.83 |
| 1 to 3 years | 1.00 |
| 4 years | 0.90 |
| 8 years or more | 0.50 |

### Location fit

- The job is remote: 1.0 for everyone.
- The candidate listed no preferred locations: 0.5. Nothing is known, so the component is neutral rather than punishing.
- The job's city is among the candidate's preferred locations: 1.0.
- Otherwise: 0.0.

## Worked examples

The job needs Python, SQL and Django, would like Docker and AWS, asks 1 to 3 years, and is a full-time job in Bengaluru.

**A. Partial match.** The candidate has Python, SQL, Docker and React, 0.5 years of experience, prefers Bengaluru and either type of work.

| Component | Weight | Fit | Points |
|---|---|---|---|
| Required skills | 55 | 2 of 3 = 0.67 | 36.7 |
| Nice-to-have skills | 10 | 1 of 2 = 0.50 | 5.0 |
| Experience | 15 | 0.5 years, below the minimum = 0.83 | 12.5 |
| Location | 10 | preferred city = 1.00 | 10.0 |
| Job type | 10 | prefers either = 1.00 | 10.0 |
| **Total** | | | **74** |

The reasons returned with it:

- Matched 2 of 3 required skills: Python, SQL.
- Missing: Django.
- Matched 1 of 2 nice-to-have skills.
- Also lists React.
- Experience is 0.5 years below the 1-3 years the job asks for.
- The job is in one of the preferred locations.
- Job type (job) matches the preference.

> The exact sum is 36.67 + 5.0 + 12.5 + 10 + 10 = 74.17, which rounds to **74**. The table rounds each row for display, so rows can look off by a tenth against the total. The API returns the rounded rows and the integer score.

**B. The same candidate against the same job with no nice-to-have skills.** Weights rescale over 90: required 61.1, experience 16.7, location 11.1, type 11.1. The score is **77** instead of 74, because the missing 10-point component no longer drags the denominator.

**C. A perfect match:** all five skills, 2 years, preferred city, prefers a job. **100**.

**D. Over-qualified:** everything as in C, but 12 years of experience. Experience fit is 0.5, so 7.5 of 15 points. **93**.

**E. Skills only:** Django, SQL and Python, but based in another city and wanting an internship. Required 55, experience 15, nothing else: **70**.

## Who appears in the results at all

A job appears in a candidate's search, and a candidate appears in an employer's ranking, only if they share **at least one required skill**. Someone matching zero required skills could still score up to 39 (45 when the job lists nice-to-have skills they happen to have) from experience, location and type alone, and listing them would fill the page with people who cannot do the job. This is a deliberate rule, and it is also what lets the database answer with an index lookup instead of scanning every row.

Candidates only search open jobs, and employers only rank candidates for jobs they own. Filters are hard filters: `job_type`, `location_id`, `remote=true` and `experience` (keep jobs whose range contains that many years) remove rows before scoring.

## Ordering and ties

Results are sorted by:

1. score, highest first;
2. number of required skills matched, highest first;
3. id, lowest first.

The last rule makes the order total, so paging never repeats or skips a row between requests, and a test fixes it.

## How it stays fast: shortlist, then score

Scoring 100,000 candidates for one job in Python takes about 7 seconds. Hireshelf does not do that:

1. **SQL shortlist.** One query walks the skill index from the job's required skills, groups by candidate, computes the *same* weighted score in SQL, and keeps the best 1,001 rows.
2. **Python score.** Only those rows are loaded in full and scored by `score_match`, which also produces the breakdown and reasons.
3. **Page.** The requested page is sliced from the sorted list and only those rows get reason text.

The one-extra row (1,001) is how the service knows that more than 1,000 matched. The response then has `"truncated": true`, and the web app says "The best 1,000 matches" instead of claiming to show everything.

### Why the shortlist is exact, not approximate

A common shortcut is to shortlist by skill overlap and then re-rank in Python. That can drop a candidate who would have ranked first once experience and location were added. Here the SQL expression repeats the Python formula term for term (`backend/app/repositories/sql_score.py`), including the rounding rule, and uses the same three-part ordering. If both sides compute the same number for every row, cutting the list at 1,000 in SQL keeps exactly the rows that Python's top 1,000 would have kept.

That is a claim, so it is tested (`tests/integration/test_shortlist.py`):

- for every row of a generated dataset, the SQL score equals the Python score;
- the shortlist, both directions, equals a brute-force scoring of everyone in the dataset, with and without a cut, and with filters;
- the query plan starts at the skill index and not at a table scan.

### Limits

- Only the top 1,000 per search are ever ranked. Pages beyond that do not exist. For a person browsing a hiring list that is not a practical limit, and the interface says so when it applies.
- Scores depend on exact skill identity. Skills come from a fixed list of 1,207 entries, which avoids spelling variants such as "ReactJS" against "React", but also means a skill that is not on the list cannot be entered.
- The experience and location curves are judgement calls. They are easy to change and are the first thing to adjust against real hiring outcomes if the system had any.
