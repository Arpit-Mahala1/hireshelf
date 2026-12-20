"""No N+1 queries: the number of SQL statements per request must not grow with the data.

Each endpoint is called against a small and a larger dataset. The count must be identical,
and within a fixed budget. A page of 50 results costs the same as a page of 5.
"""

import pytest

from tests.factories import populate
from tests.helpers import DEFAULT_PROFILE, make_candidate, make_job, register

API = "/api/v1"
BUDGET = {  # auth lookup + exactly the reads each endpoint needs
    "search": 7,
    "ranked_candidates": 7,
    "job_detail": 7,
    "my_jobs": 4,
    "profile": 4,
    "skills": 1,
    "applicants": 8,
    "my_applications": 4,
    "candidate_inbox": 4,
    "employer_inbox": 3,
    "unread": 3,
}


def count_for(client, count_queries, call) -> int:
    with count_queries() as statements:
        response = call()
    assert response.status_code == 200, response.text
    return len(statements)


def engage(employer, candidate, job) -> None:
    """One application and one message, so the newer lists have something to load."""
    applied = candidate.post(f"{API}/jobs/{job['id']}/applications", json={})
    assert applied.status_code == 201, applied.text
    profile_id = candidate.get(f"{API}/candidates/me").json()["id"]
    sent = employer.post(
        f"{API}/jobs/{job['id']}/candidates/{profile_id}/messages", json={"body": "Hello"}
    )
    assert sent.status_code == 201, sent.text


@pytest.fixture
def scenario(client, engine):
    """An employer with a job, a candidate with a profile, and bulk data to scale up."""
    employer = register(client, "employer")
    job = make_job(employer)
    candidate = make_candidate(client, {**DEFAULT_PROFILE, "location_ids": [1, 2]})
    engage(employer, candidate, job)
    return employer, candidate, job


def measure(client, count_queries, scenario) -> dict[str, int]:
    employer, candidate, job = scenario
    page = {"page_size": 50}
    calls = {
        "search": lambda: candidate.get(f"{API}/jobs/search", params=page),
        "ranked_candidates": lambda: employer.get(
            f"{API}/jobs/{job['id']}/candidates", params=page
        ),
        "job_detail": lambda: candidate.get(f"{API}/jobs/{job['id']}"),
        "my_jobs": lambda: employer.get(f"{API}/jobs/mine", params=page),
        "profile": lambda: candidate.get(f"{API}/candidates/me"),
        "skills": lambda: candidate.get(f"{API}/skills"),
        "applicants": lambda: employer.get(f"{API}/jobs/{job['id']}/applications", params=page),
        "my_applications": lambda: candidate.get(f"{API}/applications/mine", params=page),
        "candidate_inbox": lambda: candidate.get(f"{API}/conversations", params=page),
        "employer_inbox": lambda: employer.get(f"{API}/conversations", params=page),
        "unread": lambda: candidate.get(f"{API}/conversations/unread-count"),
    }
    return {name: count_for(client, count_queries, call) for name, call in calls.items()}


def test_query_count_is_flat_and_within_budget(client, engine, count_queries, scenario):
    measure(client, count_queries, scenario)  # warm the reference-data cache
    small = measure(client, count_queries, scenario)

    from app.core.cache import get_cache

    populate(engine, candidates=400, jobs=300, seed=3)
    employer, _, _ = scenario
    for i in range(30):
        extra = make_job(employer, title=f"Another role {i}")
        engage(employer, scenario[1], extra)  # longer inbox and application list
    for _ in range(10):
        engage(employer, make_candidate(client), scenario[2])  # more applicants
    get_cache().clear()
    measure(client, count_queries, scenario)  # re-warm after the clear
    large = measure(client, count_queries, scenario)

    assert large == small, f"query counts changed with data size: {small} -> {large}"
    for name, used in large.items():
        assert used <= BUDGET[name], f"{name} used {used} queries, budget is {BUDGET[name]}"


def test_repeat_search_is_served_from_cache(client, count_queries, scenario):
    _, candidate, _ = scenario
    candidate.get(f"{API}/jobs/search")
    with count_queries() as statements:
        candidate.get(f"{API}/jobs/search", params={"page": 1})
    # Auth lookup plus the profile read (profile, skills, locations). No shortlist query.
    assert len(statements) == 4
    assert not any("job_skills" in sql for sql in statements)
