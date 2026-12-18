from tests.helpers import DEFAULT_PROFILE, make_candidate, make_job, register

API = "/api/v1"


def test_candidates_are_ranked_best_first(client):
    employer = register(client, "employer")
    job = make_job(employer, required_skills=["Python", "React", "SQL"], nice_skills=["Docker"])
    strong = make_candidate(client, {**DEFAULT_PROFILE, "full_name": "Strong Match"})
    weak = make_candidate(
        client, {**DEFAULT_PROFILE, "full_name": "Weak Match", "skills": [{"name": "Python"}]}
    )
    make_candidate(client, {**DEFAULT_PROFILE, "skills": [{"name": "Go"}]})  # no overlap

    response = employer.get(f"{API}/jobs/{job['id']}/candidates")
    assert response.status_code == 200
    items = response.json()["items"]
    assert [i["candidate"]["full_name"] for i in items] == ["Strong Match", "Weak Match"]
    assert items[0]["match"]["score"] > items[1]["match"]["score"]
    assert items[1]["match"]["missing_required"] == ["React", "SQL"]
    assert strong.id and weak.id


def test_employers_never_see_candidate_emails(client):
    employer = register(client, "employer")
    job = make_job(employer)
    candidate = make_candidate(client)
    response = employer.get(f"{API}/jobs/{job['id']}/candidates")
    assert candidate.email not in response.text
    assert "email" not in response.json()["items"][0]["candidate"]


def test_only_the_owner_can_see_ranked_candidates(client):
    owner = register(client, "employer")
    other = register(client, "employer")
    candidate = make_candidate(client)
    job = make_job(owner)
    url = f"{API}/jobs/{job['id']}/candidates"
    assert owner.get(url).status_code == 200
    assert other.get(url).status_code == 404
    assert candidate.get(url).status_code == 403
    assert client.get(url).status_code == 401


def test_ranked_candidates_are_paginated_with_stable_order(client):
    employer = register(client, "employer")
    job = make_job(employer)
    created = [make_candidate(client).id for _ in range(7)]
    assert len(created) == 7
    names, scores = [], []
    for page in (1, 2, 3):
        body = employer.get(
            f"{API}/jobs/{job['id']}/candidates", params={"page": page, "page_size": 3}
        ).json()
        assert body["total"] == 7 and body["total_pages"] == 3
        names += [i["candidate"]["id"] for i in body["items"]]
        scores += [i["match"]["score"] for i in body["items"]]
    assert len(set(names)) == 7
    assert names == sorted(names)  # identical profiles: ties broken by id
    assert scores == sorted(scores, reverse=True)


def test_closed_jobs_still_show_their_candidates(client):
    employer = register(client, "employer")
    job = make_job(employer)
    make_candidate(client)
    employer.post(f"{API}/jobs/{job['id']}/close")
    assert employer.get(f"{API}/jobs/{job['id']}/candidates").json()["total"] == 1


def test_new_profiles_appear_in_rankings_after_cache_invalidation(client):
    employer = register(client, "employer")
    job = make_job(employer)
    url = f"{API}/jobs/{job['id']}/candidates"
    assert employer.get(url).json()["total"] == 0
    make_candidate(client)
    assert employer.get(url).json()["total"] == 1


def test_deleting_a_job_removes_it_and_its_skill_links(client, session):
    from sqlalchemy import func, select

    from app.models import JobSkill

    employer = register(client, "employer")
    job = make_job(employer)
    employer.delete(f"{API}/jobs/{job['id']}")
    assert session.scalar(select(func.count()).select_from(JobSkill)) == 0
