from tests.helpers import job_payload, make_candidate, make_job, register

API = "/api/v1"


def test_employer_job_lifecycle(client):
    employer = register(client, "employer")
    job = make_job(employer, nice_skills=["Docker"])
    assert job["status"] == "open"
    assert [s["name"] for s in job["required_skills"]] == ["Python", "React", "SQL"]
    assert [s["name"] for s in job["nice_skills"]] == ["Docker"]
    assert job["location"]["label"] == "Bengaluru, Karnataka"

    listing = employer.get(f"{API}/jobs/mine").json()
    assert listing["total"] == 1 and listing["items"][0]["id"] == job["id"]

    patched = employer.patch(
        f"{API}/jobs/{job['id']}", json={"title": "Senior Engineer", "max_exp": 8, "min_exp": 5}
    )
    assert patched.status_code == 200
    assert patched.json()["title"] == "Senior Engineer"
    assert len(patched.json()["required_skills"]) == 3

    closed = employer.post(f"{API}/jobs/{job['id']}/close")
    assert closed.json()["status"] == "closed"

    assert employer.delete(f"{API}/jobs/{job['id']}").status_code == 204
    assert employer.get(f"{API}/jobs/{job['id']}").status_code == 404


def test_patch_replaces_skills_and_keeps_counts_consistent(client):
    employer = register(client, "employer")
    job = make_job(employer)
    updated = employer.patch(
        f"{API}/jobs/{job['id']}",
        json={"required_skills": ["Go"], "nice_skills": ["Docker", "Kubernetes"]},
    ).json()
    assert [s["name"] for s in updated["required_skills"]] == ["Go"]
    assert [s["name"] for s in updated["nice_skills"]] == ["Docker", "Kubernetes"]


def test_job_validation(client):
    employer = register(client, "employer")
    cases = {
        "no required skills": job_payload(required_skills=[]),
        "unknown skill": job_payload(required_skills=["Quantum Plumbing"]),
        "skill in both lists": job_payload(nice_skills=["Python"]),
        "max below min": job_payload(min_exp=5, max_exp=2),
        "no location and not remote": job_payload(location_id=None, is_remote=False),
        "bad location": job_payload(location_id=987654),
        "bad type": job_payload(job_type="contract"),
        "short title": job_payload(title="ab"),
        "huge description": job_payload(description="x" * 8001),
        "control chars": job_payload(title="Dev\x00eloper"),
        "unknown field": {**job_payload(), "employer_id": 1},
        "too many skills": job_payload(required_skills=[f"S{i}" for i in range(31)]),
    }
    for label, body in cases.items():
        assert employer.post(f"{API}/jobs", json=body).status_code == 422, label


def test_remote_job_does_not_need_a_location(client):
    employer = register(client, "employer")
    response = employer.post(f"{API}/jobs", json=job_payload(location_id=None, is_remote=True))
    assert response.status_code == 201
    assert response.json()["location"] is None


def test_patch_cannot_make_job_invalid(client):
    employer = register(client, "employer")
    job = make_job(employer, min_exp=1, max_exp=3)
    response = employer.patch(f"{API}/jobs/{job['id']}", json={"min_exp": 9})
    assert response.status_code == 422


def test_candidate_cannot_manage_jobs(client):
    candidate = make_candidate(client)
    employer = register(client, "employer")
    job = make_job(employer)
    assert candidate.post(f"{API}/jobs", json=job_payload()).status_code == 403
    assert candidate.get(f"{API}/jobs/mine").status_code == 403
    assert candidate.patch(f"{API}/jobs/{job['id']}", json={"title": "Hacked"}).status_code == 403
    assert candidate.post(f"{API}/jobs/{job['id']}/close").status_code == 403
    assert candidate.delete(f"{API}/jobs/{job['id']}").status_code == 403


def test_job_detail_visibility(client):
    owner = register(client, "employer")
    other_employer = register(client, "employer")
    candidate = make_candidate(client)
    job = make_job(owner)

    open_view = candidate.get(f"{API}/jobs/{job['id']}").json()
    assert open_view["job"]["title"] == job["title"]
    assert open_view["match"]["score"] >= 1

    assert other_employer.get(f"{API}/jobs/{job['id']}").json()["match"] is None

    owner.post(f"{API}/jobs/{job['id']}/close")
    assert candidate.get(f"{API}/jobs/{job['id']}").status_code == 404
    assert other_employer.get(f"{API}/jobs/{job['id']}").status_code == 404
    assert owner.get(f"{API}/jobs/{job['id']}").status_code == 200


def test_job_detail_without_a_profile_has_no_match(client):
    employer = register(client, "employer")
    job = make_job(employer)
    candidate = register(client, "candidate")
    assert candidate.get(f"{API}/jobs/{job['id']}").json()["match"] is None


def test_mine_is_paginated_and_only_lists_own_jobs(client):
    employer = register(client, "employer")
    other = register(client, "employer")
    for i in range(5):
        make_job(employer, title=f"Role number {i}")
    make_job(other)
    page = employer.get(f"{API}/jobs/mine", params={"page": 2, "page_size": 2}).json()
    assert page["total"] == 5 and page["total_pages"] == 3 and len(page["items"]) == 2
    assert employer.get(f"{API}/jobs/mine", params={"page_size": 51}).status_code == 422
    assert employer.get(f"{API}/jobs/mine", params={"page": 0}).status_code == 422


def test_unknown_job_and_bad_ids(client):
    employer = register(client, "employer")
    assert employer.get(f"{API}/jobs/999999").status_code == 404
    assert employer.get(f"{API}/jobs/abc").status_code == 422
    assert employer.get(f"{API}/jobs/0").status_code == 422
    assert employer.get(f"{API}/jobs/99999999999999999999").status_code == 422
