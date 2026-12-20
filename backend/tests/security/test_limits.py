"""Oversized payloads, rate limiting, brute force and IP spoofing."""

from app.core.config import get_settings
from tests.helpers import PASSWORD, make_candidate, make_job, register

API = "/api/v1"
LOGIN = f"{API}/auth/login"


def login(client, email, password, **kwargs):
    return client.post(LOGIN, json={"email": email, "password": password}, **kwargs)


def test_request_body_over_the_limit_is_rejected(client):
    employer = register(client, "employer")
    huge = '{"title": "' + "x" * 200_000 + '"}'
    response = client.post(
        f"{API}/jobs",
        content=huge,
        headers={**employer.headers, "Content-Type": "application/json"},
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"


def test_chunked_body_over_the_limit_is_rejected(client):
    employer = register(client, "employer")

    def stream():
        for _ in range(30):
            yield b"x" * 10_000

    response = client.post(
        f"{API}/jobs",
        content=stream(),
        headers={**employer.headers, "Content-Type": "application/json"},
    )
    assert response.status_code == 413


def test_field_level_limits_reject_large_values_under_the_body_cap(client):
    employer = register(client, "employer")
    from tests.helpers import job_payload

    for body in (
        job_payload(description="x" * 9000),
        job_payload(title="t" * 500),
        job_payload(required_skills=["Python"] * 31),
    ):
        assert employer.post(f"{API}/jobs", json=body).status_code == 422


def test_page_size_cannot_exceed_the_maximum(client):
    candidate = make_candidate(client)
    assert candidate.get(f"{API}/jobs/search", params={"page_size": 5000}).status_code == 422
    assert candidate.get(f"{API}/jobs/search", params={"page": 10**9}).status_code == 422


def test_login_is_rate_limited_per_client(client, limits_on):
    register(client, "candidate", "limited@example.com")
    codes = [login(client, "limited@example.com", PASSWORD).status_code for _ in range(7)]
    assert codes[:4] == [200] * 4  # one request was spent on register
    assert 429 in codes
    blocked = login(client, "limited@example.com", PASSWORD)
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0
    assert blocked.json()["error"]["code"] == "rate_limited"


def test_register_is_rate_limited(client, limits_on):
    codes = [
        client.post(
            f"{API}/auth/register",
            json={"email": f"spam{i}@example.com", "password": PASSWORD, "role": "candidate"},
        ).status_code
        for i in range(8)
    ]
    assert codes[:5] == [201] * 5 and codes[5:] == [429] * 3


def test_account_locks_after_repeated_wrong_passwords(client, limits_on, monkeypatch):
    monkeypatch.setattr(limits_on, "auth_rate_limit", "1000/minute")  # isolate the account guard
    register(client, "candidate", "target@example.com")
    register(client, "candidate", "bystander@example.com")
    for _ in range(3):
        assert login(client, "target@example.com", "wrong-password-x").status_code == 401
    # Even the right password is refused while the account is locked.
    assert login(client, "target@example.com", PASSWORD).status_code == 429
    # Other accounts are unaffected.
    assert login(client, "bystander@example.com", PASSWORD).status_code == 200


def test_successful_login_resets_the_failure_count(client, limits_on, monkeypatch):
    monkeypatch.setattr(limits_on, "auth_rate_limit", "1000/minute")
    register(client, "candidate", "forgetful@example.com")
    for _ in range(2):
        login(client, "forgetful@example.com", "wrong-password-x")
    assert login(client, "forgetful@example.com", PASSWORD).status_code == 200
    for _ in range(2):
        assert login(client, "forgetful@example.com", "wrong-password-x").status_code == 401
    assert login(client, "forgetful@example.com", PASSWORD).status_code == 200


def test_spoofed_forwarded_header_cannot_evade_the_limit_without_a_proxy(client, limits_on):
    assert get_settings().trusted_proxy_count == 0
    register(client, "candidate", "spoof@example.com")
    codes = [
        login(client, "spoof@example.com", PASSWORD, headers={"X-Forwarded-For": f"10.0.0.{i}"})
        for i in range(8)
    ]
    assert 429 in [c.status_code for c in codes]


def test_behind_a_proxy_each_real_client_gets_its_own_limit(client, limits_on, monkeypatch):
    monkeypatch.setattr(limits_on, "trusted_proxy_count", 1)
    register(
        client,
        "candidate",
        "proxied@example.com",
    )

    # The proxy appends the real client address last. Earlier entries are attacker-controlled.
    def attempt(real_ip, claimed):
        header = {"X-Forwarded-For": f"{claimed}, {real_ip}"}
        return login(client, "proxied@example.com", PASSWORD, headers=header).status_code

    results = [attempt("203.0.113.9", f"1.1.1.{i}") for i in range(7)]
    assert 429 in results  # rotating the spoofed left-hand value does not help
    assert attempt("198.51.100.4", "9.9.9.9") == 200  # a different real client is unaffected


def test_search_is_rate_limited_per_user(client, limits_on):
    make_job(register(client, "employer"))
    heavy = make_candidate(client)
    light = make_candidate(client)
    codes = [heavy.get(f"{API}/jobs/search").status_code for _ in range(6)]
    assert codes == [200, 200, 200, 200, 429, 429]
    assert light.get(f"{API}/jobs/search").status_code == 200


def test_ranking_endpoint_is_rate_limited(client, limits_on):
    employer = register(client, "employer")
    job = make_job(employer)
    codes = [employer.get(f"{API}/jobs/{job['id']}/candidates").status_code for _ in range(6)]
    assert codes[-1] == 429


def test_applying_and_messaging_are_limited_per_user(client, limits_on):
    limits_on.auth_rate_limit = "50/minute"
    employer = register(client, "employer")
    job = make_job(employer)
    candidate = make_candidate(client)
    profile_id = candidate.get("/api/v1/candidates/me").json()["id"]
    url = f"/api/v1/jobs/{job['id']}/candidates/{profile_id}/messages"

    sent = [employer.post(url, json={"body": "Hi"}).status_code for _ in range(4)]
    assert sent == [201, 201, 201, 429]
    # The candidate has a separate allowance.
    applied = candidate.post(f"/api/v1/jobs/{job['id']}/applications", json={})
    assert applied.status_code == 201
