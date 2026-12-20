import pytest
from sqlalchemy.exc import IntegrityError

from app.repositories import applications as application_repo
from tests.helpers import DEFAULT_PROFILE, make_candidate, make_job, register

API = "/api/v1"
NOTE = "I have built two React projects."


@pytest.fixture
def setup(client):
    employer = register(client, "employer")
    job = make_job(employer)
    candidate = make_candidate(client)
    return employer, candidate, job


def apply(candidate, job, note=NOTE):
    return candidate.post(f"{API}/jobs/{job['id']}/applications", json={"cover_note": note})


def test_apply_shows_up_for_both_sides_without_an_email(setup):
    employer, candidate, job = setup
    response = apply(candidate, job)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "applied"
    assert body["cover_note"] == NOTE
    assert body["job"]["title"] == job["title"]

    mine = candidate.get(f"{API}/applications/mine").json()
    assert mine["total"] == 1
    assert mine["items"][0]["id"] == body["id"]
    assert candidate.get(f"{API}/jobs/{job['id']}").json()["application"]["status"] == "applied"

    applicants = employer.get(f"{API}/jobs/{job['id']}/applications")
    item = applicants.json()["items"][0]
    assert item["candidate"]["full_name"] == "Asha Verma"
    assert item["match"]["score"] > 0
    assert candidate.email not in applicants.text


def test_the_note_is_optional(setup):
    _, candidate, job = setup
    response = candidate.post(f"{API}/jobs/{job['id']}/applications", json={})
    assert response.status_code == 201
    assert response.json()["cover_note"] == ""


@pytest.mark.parametrize("payload", [{"cover_note": "x" * 2001}, {"status": "shortlisted"}])
def test_bad_input_is_rejected(setup, payload):
    _, candidate, job = setup
    response = candidate.post(f"{API}/jobs/{job['id']}/applications", json=payload)
    assert response.status_code == 422


def test_cannot_apply_twice(setup):
    _, candidate, job = setup
    apply(candidate, job)
    again = apply(candidate, job)
    assert again.status_code == 409
    assert again.json()["error"]["message"] == "You have already applied to this job."


def test_two_applications_at_once_end_in_a_conflict(setup, monkeypatch):
    _, candidate, job = setup

    def lose_the_race(db, *_args):
        raise IntegrityError("insert", {}, Exception("unique"))

    monkeypatch.setattr(application_repo, "create", lose_the_race)
    assert apply(candidate, job).status_code == 409


def test_a_profile_is_needed_to_apply(client, setup):
    _, _, job = setup
    newcomer = register(client, "candidate")
    assert apply(newcomer, job).status_code == 422
    assert newcomer.get(f"{API}/applications/mine").json()["total"] == 0


def test_cannot_apply_to_a_closed_or_missing_job(setup):
    employer, candidate, job = setup
    employer.post(f"{API}/jobs/{job['id']}/close")
    assert apply(candidate, job).status_code == 404
    assert apply(candidate, {"id": 999_999}).status_code == 404


def test_applicants_are_ranked_by_match_score(client, setup):
    employer, strong, job = setup
    weak_profile = {**DEFAULT_PROFILE, "full_name": "Sam Lee", "skills": [{"name": "SQL"}]}
    weak = make_candidate(client, weak_profile)
    apply(strong, job)
    apply(weak, job)  # newer, but a worse match

    page = employer.get(f"{API}/jobs/{job['id']}/applications", params={"page_size": 1}).json()
    assert page["total"] == 2
    assert page["total_pages"] == 2
    assert page["items"][0]["candidate"]["full_name"] == "Asha Verma"


def test_employer_decides_and_the_candidate_sees_it(setup):
    employer, candidate, job = setup
    application = apply(candidate, job).json()
    url = f"{API}/applications/{application['id']}"

    assert employer.patch(url, json={"status": "shortlisted"}).json()["status"] == "shortlisted"
    assert candidate.get(f"{API}/applications/mine").json()["items"][0]["status"] == "shortlisted"
    assert employer.patch(url, json={"status": "rejected"}).status_code == 200
    for status in ("applied", "withdrawn", "hired"):
        assert employer.patch(url, json={"status": status}).status_code == 422


def test_withdraw_then_apply_again(setup):
    employer, candidate, job = setup
    application = apply(candidate, job).json()
    withdraw = f"{API}/applications/{application['id']}/withdraw"

    assert candidate.post(withdraw).json()["status"] == "withdrawn"
    assert employer.get(f"{API}/jobs/{job['id']}/applications").json()["total"] == 0
    decision = employer.patch(
        f"{API}/applications/{application['id']}", json={"status": "shortlisted"}
    )
    assert decision.status_code == 409

    again = apply(candidate, job, "Back again.")
    assert again.status_code == 201
    assert again.json()["id"] == application["id"]
    assert again.json()["cover_note"] == "Back again."


def test_a_rejection_cannot_be_undone_by_reapplying(setup):
    employer, candidate, job = setup
    application = apply(candidate, job).json()
    employer.patch(f"{API}/applications/{application['id']}", json={"status": "rejected"})

    assert candidate.post(f"{API}/applications/{application['id']}/withdraw").status_code == 409
    assert apply(candidate, job).status_code == 409


def test_other_people_cannot_touch_an_application(client, setup):
    _, candidate, job = setup
    application = apply(candidate, job).json()
    other_candidate = make_candidate(client)
    other_employer = register(client, "employer")
    url = f"{API}/applications/{application['id']}"

    assert other_candidate.post(f"{url}/withdraw").status_code == 404
    assert other_employer.patch(url, json={"status": "rejected"}).status_code == 404
    assert other_employer.get(f"{API}/jobs/{job['id']}/applications").status_code == 404
    assert other_candidate.get(f"{API}/applications/mine").json()["total"] == 0
    assert other_candidate.get(f"{API}/jobs/{job['id']}").json()["application"] is None


@pytest.mark.parametrize("remove", ["job", "profile"])
def test_deleting_the_job_or_profile_removes_the_application(setup, remove):
    employer, candidate, job = setup
    apply(candidate, job)
    employer.post(
        f"{API}/jobs/{job['id']}/candidates/{_profile_id(candidate)}/messages",
        json={"body": "Hello"},
    )
    if remove == "job":
        assert employer.delete(f"{API}/jobs/{job['id']}").status_code == 204
        assert candidate.get(f"{API}/applications/mine").json()["total"] == 0
    else:
        assert candidate.delete(f"{API}/candidates/me").status_code == 204
        assert employer.get(f"{API}/jobs/{job['id']}/applications").json()["total"] == 0
    assert employer.get(f"{API}/conversations").json()["total"] == 0


def _profile_id(candidate) -> int:
    return candidate.get(f"{API}/candidates/me").json()["id"]
