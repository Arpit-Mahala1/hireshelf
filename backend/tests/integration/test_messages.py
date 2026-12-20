import pytest

from app.repositories import conversations as conversation_repo
from tests.helpers import DEFAULT_PROFILE, make_candidate, make_job, register

API = "/api/v1"


@pytest.fixture
def setup(client):
    employer = register(client, "employer")
    job = make_job(employer)
    candidate = make_candidate(client)
    return employer, candidate, job


def profile_id(candidate) -> int:
    return candidate.get(f"{API}/candidates/me").json()["id"]


def contact(employer, job, candidate, body="Hello Asha, are you free this week?"):
    url = f"{API}/jobs/{job['id']}/candidates/{profile_id(candidate)}/messages"
    return employer.post(url, json={"body": body})


def unread(account) -> int:
    return account.get(f"{API}/conversations/unread-count").json()["unread"]


def test_employer_writes_candidate_reads_and_replies(setup):
    employer, candidate, job = setup
    sent = contact(employer, job, candidate)
    assert sent.status_code == 201, sent.text
    conversation = f"{API}/conversations/{sent.json()['conversation_id']}"
    assert unread(candidate) == 1
    assert unread(employer) == 0

    inbox = candidate.get(f"{API}/conversations").json()
    assert inbox["total"] == 1
    assert inbox["items"][0]["counterpart"] == "Northwind Labs"
    assert inbox["items"][0]["unread"] == 1
    assert candidate.post(f"{conversation}/read").status_code == 204
    assert unread(candidate) == 0

    reply = candidate.post(f"{conversation}/messages", json={"body": "Yes,\nThursday works."})
    assert reply.status_code == 201
    assert unread(employer) == 1

    thread = employer.get(conversation)
    assert [m["mine"] for m in thread.json()["messages"]] == [True, False]
    assert thread.json()["messages"][1]["body"] == "Yes,\nThursday works."
    assert thread.json()["counterpart"] == "Asha Verma"
    listing = employer.get(f"{API}/conversations").json()["items"][0]
    assert listing["last_message"] == "Yes,\nThursday works."
    for text in (thread.text, candidate.get(conversation).text):
        assert candidate.email not in text
        assert employer.email not in text


def test_a_second_message_joins_the_same_conversation(setup):
    employer, candidate, job = setup
    first = contact(employer, job, candidate).json()
    second = contact(employer, job, candidate, "One more thing.").json()
    assert second["conversation_id"] == first["conversation_id"]
    mine = candidate.get(f"{API}/conversations/{first['conversation_id']}").json()
    assert len(mine["messages"]) == 2


def test_the_conversation_is_linked_from_the_application(setup):
    employer, candidate, job = setup
    candidate.post(f"{API}/jobs/{job['id']}/applications", json={})
    assert candidate.get(f"{API}/applications/mine").json()["items"][0]["conversation_id"] is None
    conversation_id = contact(employer, job, candidate).json()["conversation_id"]

    mine = candidate.get(f"{API}/applications/mine").json()["items"][0]
    assert mine["conversation_id"] == conversation_id
    theirs = employer.get(f"{API}/jobs/{job['id']}/applications").json()["items"][0]
    assert theirs["conversation_id"] == conversation_id


@pytest.mark.parametrize("body", ["", "   ", "x" * 2001, "bell\x07"])
def test_message_text_is_validated(setup, body):
    employer, candidate, job = setup
    assert contact(employer, job, candidate, body).status_code == 422


def test_only_people_who_match_or_applied_can_be_contacted(client, setup):
    employer, _, job = setup
    designer = make_candidate(client, {**DEFAULT_PROFILE, "skills": [{"name": "Figma"}]})
    assert contact(employer, job, designer).status_code == 404

    designer.post(f"{API}/jobs/{job['id']}/applications", json={})
    assert contact(employer, job, designer).status_code == 201


def test_missing_candidate_and_missing_conversation_are_404(setup):
    employer, candidate, job = setup
    url = f"{API}/jobs/{job['id']}/candidates/999999/messages"
    assert employer.post(url, json={"body": "Hi"}).status_code == 404
    assert employer.get(f"{API}/conversations/999999").status_code == 404
    assert candidate.post(f"{API}/conversations/999999/read").status_code == 404


def test_outsiders_cannot_see_or_join_a_conversation(client, setup):
    employer, candidate, job = setup
    conversation_id = contact(employer, job, candidate).json()["conversation_id"]
    url = f"{API}/conversations/{conversation_id}"
    outsiders = [
        make_candidate(client),
        register(client, "candidate"),  # no profile yet
        register(client, "employer"),
    ]
    for outsider in outsiders:
        assert outsider.get(url).status_code == 404
        assert outsider.post(f"{url}/messages", json={"body": "Hi"}).status_code == 404
        assert outsider.post(f"{url}/read").status_code == 404
        assert outsider.get(f"{API}/conversations").json()["total"] == 0
        assert unread(outsider) == 0
    assert unread(candidate) == 1


def test_cannot_contact_from_someone_elses_job(client, setup):
    _, candidate, job = setup
    assert contact(register(client, "employer"), job, candidate).status_code == 404


def test_closed_job_allows_replies_but_no_new_conversations(client, setup):
    employer, candidate, job = setup
    conversation_id = contact(employer, job, candidate).json()["conversation_id"]
    other = make_candidate(client)
    employer.post(f"{API}/jobs/{job['id']}/close")

    assert contact(employer, job, other).status_code == 422
    assert contact(employer, job, candidate, "Following up.").status_code == 201
    reply = candidate.post(
        f"{API}/conversations/{conversation_id}/messages", json={"body": "Thanks."}
    )
    assert reply.status_code == 201


def test_a_long_thread_shows_the_most_recent_messages(setup, monkeypatch):
    employer, candidate, job = setup
    monkeypatch.setattr(conversation_repo, "MAX_MESSAGES", 2)
    for text in ("one", "two", "three"):
        conversation_id = contact(employer, job, candidate, text).json()["conversation_id"]
    thread = candidate.get(f"{API}/conversations/{conversation_id}").json()
    assert [m["body"] for m in thread["messages"]] == ["two", "three"]
