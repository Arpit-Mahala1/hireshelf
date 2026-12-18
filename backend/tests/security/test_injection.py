"""SQL injection and cross-site scripting payloads."""

import pytest
from sqlalchemy import func, select

from app.models import Job, User
from tests.helpers import DEFAULT_PROFILE, job_payload, make_candidate, make_job, register

API = "/api/v1"

SQLI = [
    "' OR '1'='1",
    "'; DROP TABLE users;--",
    "1; DROP TABLE jobs",
    "' UNION SELECT id, email, password_hash, role, created_at FROM users--",
    "Robert'); DROP TABLE jobs;--",
    "1 OR 1=1",
    '" OR ""="',
    "' OR 1=1 LIMIT 1 OFFSET 1--",
    "%27%20OR%201%3D1",
    "admin'--",
    "1' AND SLEEP(5)--",
    "\\'; SELECT * FROM sqlite_master;--",
]
XSS = [
    "<script>alert(1)</script>",
    "<img src=x onerror=alert(1)>",
    '"><svg/onload=alert(1)>',
    "javascript:alert(1)",
    "<iframe src=javascript:alert(1)>",
    "';alert(String.fromCharCode(88,83,83))//",
]


def table_counts(session) -> tuple[int, int]:
    return (
        session.scalar(select(func.count()).select_from(User)),
        session.scalar(select(func.count()).select_from(Job)),
    )


@pytest.mark.parametrize("payload", SQLI)
def test_sql_payloads_in_query_parameters_never_reach_the_database(client, session, payload):
    candidate = make_candidate(client)
    employer = register(client, "employer")
    make_job(employer)
    before = table_counts(session)

    responses = [
        candidate.get(f"{API}/jobs/search", params={"skills": payload}),
        candidate.get(f"{API}/jobs/search", params={"job_type": payload}),
        candidate.get(f"{API}/jobs/search", params={"location_id": payload}),
        candidate.get(f"{API}/jobs/search", params={"experience": payload}),
        candidate.get(f"{API}/jobs/search", params={"page": payload}),
        candidate.get(f"{API}/skills", params={"q": payload}),
        candidate.get(f"{API}/locations", params={"q": payload}),
    ]
    assert all(r.status_code in (200, 422) for r in responses), [r.status_code for r in responses]
    assert table_counts(session) == before
    # An injected OR clause must not widen results: the only job needs Python/React/SQL.
    skills_query = responses[0]
    assert skills_query.status_code == 422


@pytest.mark.parametrize("payload", SQLI)
def test_sql_payloads_in_path_parameters(client, payload):
    employer = register(client, "employer")
    for path in (f"/jobs/{payload}", f"/jobs/{payload}/candidates"):
        assert employer.get(f"{API}{path}").status_code in (404, 422)


@pytest.mark.parametrize("payload", SQLI)
def test_sql_payloads_in_login_and_register(client, session, payload):
    before = table_counts(session)
    register(client, "candidate", "victim@example.com")
    as_email = client.post(
        f"{API}/auth/login", json={"email": payload, "password": "whatever-pw-1"}
    )
    as_password = client.post(
        f"{API}/auth/login", json={"email": "victim@example.com", "password": payload}
    )
    assert as_email.status_code == 422
    assert as_password.status_code == 401
    registered = client.post(
        f"{API}/auth/register",
        json={"email": payload, "password": "a-long-enough-pw", "role": "candidate"},
    )
    assert registered.status_code == 422
    assert table_counts(session)[0] == before[0] + 1  # only the legitimate account


@pytest.mark.parametrize("payload", SQLI)
def test_sql_payloads_in_free_text_are_stored_as_plain_data(client, session, payload):
    employer = register(client, "employer")
    body = job_payload(
        title=f"Dev {payload}", company=f"Co {payload}", description=f"{payload} " * 6
    )
    created = employer.post(f"{API}/jobs", json=body)
    assert created.status_code == 201
    assert created.json()["title"] == f"Dev {payload}"
    fetched = employer.get(f"{API}/jobs/{created.json()['id']}").json()["job"]
    assert fetched["title"] == f"Dev {payload}"
    assert table_counts(session)[1] == 1


@pytest.mark.parametrize("payload", SQLI + XSS)
def test_profile_fields_reject_hostile_input_instead_of_storing_it(client, payload):
    candidate = register(client, "candidate")
    for field, value in (
        ("skills", [{"name": payload}]),
        ("location_ids", [payload]),
        ("job_type_pref", payload),
    ):
        response = candidate.put(f"{API}/candidates/me", json={**DEFAULT_PROFILE, field: value})
        assert response.status_code == 422, (field, payload)
        assert payload not in response.text


@pytest.mark.parametrize("payload", SQLI + XSS)
def test_names_are_allow_listed_and_anything_accepted_is_stored_verbatim(client, session, payload):
    """A name may contain an apostrophe or hyphen (O'Brien), so some payloads are legal text.

    The guarantee is: markup and SQL punctuation outside the allow-list is rejected, and
    anything that is accepted is stored literally and returned as JSON, never executed.
    """
    candidate = register(client, "candidate")
    before = table_counts(session)
    response = candidate.put(f"{API}/candidates/me", json={**DEFAULT_PROFILE, "full_name": payload})
    if response.status_code == 422:
        assert payload not in response.text
    else:
        assert response.json()["full_name"] == payload
        assert response.headers["content-type"].startswith("application/json")
    assert table_counts(session) == before


@pytest.mark.parametrize("payload", XSS)
def test_script_payloads_are_data_and_never_served_as_html(client, payload):
    employer = register(client, "employer")
    candidate = make_candidate(client)
    created = employer.post(
        f"{API}/jobs",
        json=job_payload(title=f"Dev {payload}", company=payload + " Ltd", description=payload * 3),
    )
    assert created.status_code == 201
    job_id = created.json()["id"]
    for response in (
        employer.get(f"{API}/jobs/{job_id}"),
        candidate.get(f"{API}/jobs/search"),
        employer.get(f"{API}/jobs/mine"),
    ):
        assert response.headers["content-type"].startswith("application/json")
        assert response.headers["x-content-type-options"] == "nosniff"
        assert "default-src 'none'" in response.headers["content-security-policy"]


def test_validation_errors_do_not_reflect_input(client):
    candidate = register(client, "candidate")
    marker = "<b>reflected-marker</b>"
    for bad in (
        candidate.put(f"{API}/candidates/me", json={**DEFAULT_PROFILE, "full_name": marker}),
        candidate.get(f"{API}/jobs/search", params={"skills": marker}),
        client.post(f"{API}/auth/login", json={"email": marker, "password": "x"}),
        candidate.get(f"{API}/jobs/{marker}"),
    ):
        assert bad.status_code in (401, 404, 422)
        assert "reflected-marker" not in bad.text


def test_unknown_skill_message_only_contains_allow_listed_characters(client):
    candidate = register(client, "candidate")
    response = candidate.put(
        f"{API}/candidates/me", json={**DEFAULT_PROFILE, "skills": [{"name": "alert(1)"}]}
    )
    message = response.json()["error"]["fields"][0]["message"]
    assert not any(ch in message for ch in "<>\"'`")
