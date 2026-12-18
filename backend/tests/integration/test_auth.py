from tests.helpers import PASSWORD, register

API = "/api/v1"


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_register_returns_token_and_user(client):
    response = client.post(
        f"{API}/auth/register",
        json={"email": "New.User@Example.com", "password": PASSWORD, "role": "candidate"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["user"]["email"] == "new.user@example.com"
    assert body["user"]["role"] == "candidate"
    assert "password" not in str(body)
    assert body["expires_in"] == 3600


def test_register_rejects_duplicate_email_case_insensitively(client):
    register(client, "candidate", "dup@example.com")
    response = client.post(
        f"{API}/auth/register",
        json={"email": "DUP@example.com", "password": PASSWORD, "role": "employer"},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


def test_register_validation(client):
    bad_bodies = [
        {"email": "not-an-email", "password": PASSWORD, "role": "candidate"},
        {"email": "a@example.com", "password": "short", "role": "candidate"},
        {"email": "a@example.com", "password": PASSWORD, "role": "admin"},
        {"email": "a@example.com", "password": PASSWORD},
        {"email": "a@example.com", "password": PASSWORD, "role": "candidate", "is_admin": True},
    ]
    for body in bad_bodies:
        response = client.post(f"{API}/auth/register", json=body)
        assert response.status_code == 422, body
        assert response.json()["error"]["code"] == "validation_error"


def test_login_success_and_failures(client):
    register(client, "employer", "boss@example.com")
    ok = client.post(f"{API}/auth/login", json={"email": "BOSS@example.com", "password": PASSWORD})
    assert ok.status_code == 200
    assert ok.json()["user"]["role"] == "employer"

    wrong_password = client.post(
        f"{API}/auth/login", json={"email": "boss@example.com", "password": "wrong-password"}
    )
    unknown_email = client.post(
        f"{API}/auth/login", json={"email": "nobody@example.com", "password": PASSWORD}
    )
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()  # no hint about which part was wrong


def test_me_requires_a_valid_token(client):
    account = register(client, "candidate")
    assert account.get(f"{API}/auth/me").json()["id"] == account.id
    assert client.get(f"{API}/auth/me").status_code == 401
    bad = client.get(f"{API}/auth/me", headers={"Authorization": "Bearer nonsense"})
    assert bad.status_code == 401
    assert bad.headers["www-authenticate"] == "Bearer"


def test_logout_revokes_the_token(client):
    account = register(client, "candidate")
    assert account.post(f"{API}/auth/logout").status_code == 204
    assert account.get(f"{API}/auth/me").status_code == 401
    # Logging out twice with the dead token is simply unauthorized, not an error page.
    assert account.post(f"{API}/auth/logout").status_code == 401


def test_logout_does_not_affect_other_sessions(client):
    first = register(client, "candidate", "same@example.com")
    login = client.post(
        f"{API}/auth/login", json={"email": "same@example.com", "password": PASSWORD}
    )
    second_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    first.post(f"{API}/auth/logout")
    assert client.get(f"{API}/auth/me", headers=second_headers).status_code == 200
