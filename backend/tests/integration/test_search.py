import pytest

from tests.helpers import DEFAULT_PROFILE, make_candidate, make_job, register

API = "/api/v1"
SEARCH = f"{API}/jobs/search"


def ids(response) -> list[int]:
    return [item["job"]["id"] for item in response.json()["items"]]


def test_results_are_ranked_with_score_and_reasons(client):
    employer = register(client, "employer")
    full = make_job(employer, title="Full match role")
    partial = make_job(
        employer, title="Partial match role", required_skills=["Python", "Go", "Rust"]
    )
    make_job(employer, title="Unrelated role", required_skills=["Go", "Rust"])
    candidate = make_candidate(client)

    response = candidate.get(SEARCH)
    assert response.status_code == 200
    assert ids(response) == [full["id"], partial["id"]]  # no skill overlap, no result

    top = response.json()["items"][0]["match"]
    assert top["matched_required"] == ["Python", "React", "SQL"]
    assert top["missing_required"] == []
    assert top["extra_skills"] == ["JavaScript"]
    assert top["reasons"][0].startswith("Matched 3 of 3 required skills")
    assert {c["key"] for c in top["components"]} == {
        "required_skills",
        "experience",
        "location",
        "job_type",
    }
    assert sum(c["points"] for c in top["components"]) == pytest.approx(top["score"], abs=1)

    low = response.json()["items"][1]["match"]
    assert low["score"] < top["score"]
    assert low["missing_required"] == ["Go", "Rust"]


def test_closed_jobs_are_not_listed(client):
    employer = register(client, "employer")
    job = make_job(employer)
    candidate = make_candidate(client)
    assert ids(candidate.get(SEARCH)) == [job["id"]]
    employer.post(f"{API}/jobs/{job['id']}/close")
    assert ids(candidate.get(SEARCH)) == []  # also proves the cache was invalidated


def test_filters(client):
    employer = register(client, "employer")
    intern = make_job(employer, title="Intern role", job_type="internship", min_exp=0, max_exp=1)
    remote = make_job(employer, title="Remote role", is_remote=True, location_id=None)
    senior = make_job(employer, title="Senior role", min_exp=6, max_exp=10, location_id=2)
    candidate = make_candidate(client)

    assert ids(candidate.get(SEARCH, params={"job_type": "internship"})) == [intern["id"]]
    assert ids(candidate.get(SEARCH, params={"remote": "true"})) == [remote["id"]]
    assert ids(candidate.get(SEARCH, params={"location_id": 2})) == [senior["id"]]
    eligible = ids(candidate.get(SEARCH, params={"experience": 1}))
    assert senior["id"] not in eligible and intern["id"] in eligible
    assert ids(candidate.get(SEARCH, params={"experience": 8})) == [senior["id"]]


def test_skills_parameter_overrides_the_profile(client):
    employer = register(client, "employer")
    go_job = make_job(employer, required_skills=["Go", "Docker"])
    candidate = make_candidate(client)
    assert ids(candidate.get(SEARCH)) == []
    found = candidate.get(SEARCH, params=[("skills", "Go"), ("skills", "docker")])
    assert ids(found) == [go_job["id"]]
    assert found.json()["items"][0]["match"]["score"] >= 90


def test_search_errors(client):
    candidate = make_candidate(client)
    assert candidate.get(SEARCH, params={"skills": "Nonexistent Thing"}).status_code == 422
    assert candidate.get(SEARCH, params={"skills": "x" * 80}).status_code == 422
    assert candidate.get(SEARCH, params={"job_type": "freelance"}).status_code == 422
    assert candidate.get(SEARCH, params={"experience": -3}).status_code == 422
    assert candidate.get(SEARCH, params={"page_size": 51}).status_code == 422
    assert candidate.get(SEARCH, params={"page": 0}).status_code == 422


def test_search_needs_a_profile_with_skills(client):
    no_profile = register(client, "candidate")
    response = no_profile.get(SEARCH)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "profile_required"

    empty = register(client, "candidate")
    empty.put(f"{API}/candidates/me", json={**DEFAULT_PROFILE, "skills": []})
    assert empty.get(SEARCH).status_code == 422


def test_search_is_for_candidates_only(client):
    assert register(client, "employer").get(SEARCH).status_code == 403
    assert client.get(SEARCH).status_code == 401


def test_pagination_is_stable_and_complete(client):
    employer = register(client, "employer")
    created = [make_job(employer, title=f"Identical role {i}")["id"] for i in range(12)]
    candidate = make_candidate(client)

    seen = []
    for page in (1, 2, 3):
        response = candidate.get(SEARCH, params={"page": page, "page_size": 5})
        body = response.json()
        assert body["total"] == 12 and body["total_pages"] == 3
        seen.extend(ids(response))
    assert seen == sorted(created)  # equal scores are ordered by id, so pages never overlap
    assert candidate.get(SEARCH, params={"page": 4, "page_size": 5}).json()["items"] == []


def test_editing_the_profile_refreshes_cached_results(client):
    employer = register(client, "employer")
    make_job(employer, required_skills=["Go"])
    candidate = make_candidate(client)
    assert ids(candidate.get(SEARCH)) == []
    candidate.patch(f"{API}/candidates/me", json={"skills": [{"name": "Go"}]})
    assert len(ids(candidate.get(SEARCH))) == 1


def test_remote_job_scores_location_fully_even_without_preferences(client):
    employer = register(client, "employer")
    make_job(employer, is_remote=True, location_id=None)
    candidate = make_candidate(client)
    components = candidate.get(SEARCH).json()["items"][0]["match"]["components"]
    assert next(c for c in components if c["key"] == "location")["fit"] == 1.0
