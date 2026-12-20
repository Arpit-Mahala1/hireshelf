"""Role escalation and insecure direct object reference (IDOR) tests."""

import pytest
from sqlalchemy import select

from app.models import CandidateProfile, Job
from tests.helpers import DEFAULT_PROFILE, job_payload, make_candidate, make_job, register

API = "/api/v1"

EMPLOYER_ONLY = [
    ("post", "/jobs", {"json": job_payload()}),
    ("get", "/jobs/mine", {}),
    ("patch", "/jobs/1", {"json": {"title": "Changed title"}}),
    ("post", "/jobs/1/close", {}),
    ("delete", "/jobs/1", {}),
    ("get", "/jobs/1/candidates", {}),
    ("get", "/jobs/1/applications", {}),
    ("patch", "/applications/1", {"json": {"status": "rejected"}}),
    ("post", "/jobs/1/candidates/1/messages", {"json": {"body": "Hi"}}),
]
CANDIDATE_ONLY = [
    ("get", "/candidates/me", {}),
    ("put", "/candidates/me", {"json": DEFAULT_PROFILE}),
    ("patch", "/candidates/me", {"json": {"full_name": "Sam Lee"}}),
    ("delete", "/candidates/me", {}),
    ("get", "/jobs/search", {}),
    ("post", "/jobs/1/applications", {"json": {}}),
    ("get", "/applications/mine", {}),
    ("post", "/applications/1/withdraw", {}),
]
ANY_SIGNED_IN = [
    ("get", "/auth/me", {}),
    ("get", "/skills", {}),
    ("get", "/locations", {}),
    ("get", "/jobs/1", {}),
    ("post", "/auth/logout", {}),
    ("get", "/conversations", {}),
    ("get", "/conversations/unread-count", {}),
    ("get", "/conversations/1", {}),
    ("post", "/conversations/1/messages", {"json": {"body": "Hi"}}),
    ("post", "/conversations/1/read", {}),
]


@pytest.mark.parametrize(
    ("method", "path", "kwargs"), EMPLOYER_ONLY + CANDIDATE_ONLY + ANY_SIGNED_IN
)
def test_anonymous_requests_are_rejected_everywhere(client, method, path, kwargs):
    assert getattr(client, method)(f"{API}{path}", **kwargs).status_code == 401


@pytest.mark.parametrize(("method", "path", "kwargs"), EMPLOYER_ONLY)
def test_candidates_cannot_use_employer_endpoints(client, method, path, kwargs):
    candidate = make_candidate(client)
    assert getattr(candidate, method)(f"{API}{path}", **kwargs).status_code == 403


@pytest.mark.parametrize(("method", "path", "kwargs"), CANDIDATE_ONLY)
def test_employers_cannot_use_candidate_endpoints(client, method, path, kwargs):
    employer = register(client, "employer")
    assert getattr(employer, method)(f"{API}{path}", **kwargs).status_code == 403


def test_cannot_register_as_an_unknown_or_privileged_role(client):
    for role in ("admin", "superuser", "root", "", "Candidate "):
        response = client.post(
            f"{API}/auth/register",
            json={"email": "x@example.com", "password": "a-long-enough-pw", "role": role},
        )
        assert response.status_code == 422, role


def test_employer_cannot_touch_another_employers_job(client, session):
    owner = register(client, "employer")
    intruder = register(client, "employer")
    job = make_job(owner, title="Original title")
    url = f"{API}/jobs/{job['id']}"

    assert intruder.patch(url, json={"title": "Hijacked title"}).status_code == 404
    assert intruder.post(f"{url}/close").status_code == 404
    assert intruder.get(f"{url}/candidates").status_code == 404
    assert intruder.delete(url).status_code == 404

    stored = session.execute(select(Job).where(Job.id == job["id"])).scalar_one()
    assert stored.title == "Original title" and stored.status == "open"
    assert intruder.get(f"{API}/jobs/mine").json()["total"] == 0


def test_missing_and_forbidden_jobs_look_identical(client):
    """A 404 for 'not yours' and 'does not exist' must be indistinguishable."""
    owner = register(client, "employer")
    intruder = register(client, "employer")
    job = make_job(owner)
    not_yours = intruder.patch(f"{API}/jobs/{job['id']}", json={"title": "Nope nope"})
    missing = intruder.patch(f"{API}/jobs/999999", json={"title": "Nope nope"})
    assert not_yours.status_code == missing.status_code == 404
    assert not_yours.json() == missing.json()


def test_candidate_edits_only_ever_change_their_own_profile(client, session):
    first = make_candidate(client, {**DEFAULT_PROFILE, "full_name": "First Person"})
    second = make_candidate(client, {**DEFAULT_PROFILE, "full_name": "Second Person"})
    first.patch(f"{API}/candidates/me", json={"full_name": "Renamed Person"})
    first.delete(f"{API}/candidates/me")
    names = {p.full_name for p in session.execute(select(CandidateProfile)).scalars()}
    assert names == {"Second Person"}
    assert second.get(f"{API}/candidates/me").json()["full_name"] == "Second Person"


def test_no_endpoint_exposes_a_profile_by_id(client):
    first = make_candidate(client)
    second = make_candidate(client)
    for path in (f"/candidates/{first.id}", "/candidates", "/users/1", f"/users/{second.id}"):
        assert second.get(f"{API}{path}").status_code in (404, 405)


def test_other_employers_job_stays_hidden_once_closed(client):
    owner = register(client, "employer")
    other = register(client, "employer")
    candidate = make_candidate(client)
    job = make_job(owner)
    owner.post(f"{API}/jobs/{job['id']}/close")
    assert candidate.get(f"{API}/jobs/{job['id']}").status_code == 404
    assert other.get(f"{API}/jobs/{job['id']}").status_code == 404


def test_mass_assignment_is_blocked(client, session):
    employer = register(client, "employer")
    other = register(client, "employer")
    job = make_job(employer)
    attempts = [
        (employer.patch, f"{API}/jobs/{job['id']}", {"employer_id": other.id}),
        (employer.patch, f"{API}/jobs/{job['id']}", {"status": "open", "id": 99}),
        (employer.post, f"{API}/jobs", {**job_payload(), "employer_id": other.id}),
    ]
    for call, url, body in attempts:
        assert call(url, json=body).status_code == 422
    candidate = register(client, "candidate")
    for extra in ({"user_id": other.id}, {"id": 1}, {"role": "employer"}):
        assert (
            candidate.put(f"{API}/candidates/me", json={**DEFAULT_PROFILE, **extra}).status_code
            == 422
        )
    owners = {j.employer_id for j in session.execute(select(Job)).scalars()}
    assert owners == {employer.id}


def test_employer_view_of_candidates_has_no_contact_data(client):
    employer = register(client, "employer")
    job = make_job(employer)
    candidate = make_candidate(client)
    body = employer.get(f"{API}/jobs/{job['id']}/candidates").text
    assert candidate.email not in body
    assert "password" not in body.lower()
