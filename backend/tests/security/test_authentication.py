"""Broken authentication: forged, expired, tampered and malformed credentials."""

import base64
import json

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.core.config import Settings
from app.models import User
from tests.helpers import PASSWORD, register

ME = "/api/v1/auth/me"


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize(
    "header",
    [
        None,
        "",
        "Bearer",
        "Bearer ",
        "Basic dXNlcjpwYXNz",
        "Token abc",
        "bearer-only",
        "Bearer a b c",
    ],
)
def test_missing_or_malformed_authorization_header(client, header):
    headers = {"Authorization": header} if header is not None else {}
    assert client.get(ME, headers=headers).status_code == 401


def test_tampered_signature_is_rejected(client):
    token = register(client, "candidate").token
    head, body, signature = token.split(".")
    flipped = signature[:-2] + ("AA" if not signature.endswith("AA") else "BB")
    assert client.get(ME, headers=bearer(f"{head}.{body}.{flipped}")).status_code == 401


def test_payload_swap_without_resigning_is_rejected(client):
    victim = register(client, "candidate")
    attacker = register(client, "candidate")
    head, _, signature = attacker.token.split(".")
    payload = json.loads(base64.urlsafe_b64decode(attacker.token.split(".")[1] + "=="))
    payload["sub"] = str(victim.id)
    body = base64.urlsafe_b64encode(json.dumps(payload).encode()).rstrip(b"=").decode()
    assert client.get(ME, headers=bearer(f"{head}.{body}.{signature}")).status_code == 401


def test_token_signed_with_another_key_is_rejected(client, forge):
    account = register(client, "candidate")
    token = forge(account.id, secret="an-attacker-guessed-secret-value-0000")
    assert client.get(ME, headers=bearer(token)).status_code == 401


def test_alg_none_token_is_rejected(client):
    account = register(client, "candidate")
    header = base64.urlsafe_b64encode(b'{"alg":"none","typ":"JWT"}').rstrip(b"=").decode()
    payload = {"sub": str(account.id), "jti": "x", "exp": 9999999999}
    body = base64.urlsafe_b64encode(json.dumps(payload).encode()).rstrip(b"=").decode()
    assert client.get(ME, headers=bearer(f"{header}.{body}.")).status_code == 401


def test_expired_token_is_rejected(client, forge):
    account = register(client, "candidate")
    assert client.get(ME, headers=bearer(forge(account.id, exp=1))).status_code == 401


def test_token_without_expiry_is_rejected(client, forge):
    account = register(client, "candidate")
    assert client.get(ME, headers=bearer(forge(account.id, exp=None))).status_code == 401


def test_token_for_a_user_that_does_not_exist_is_rejected(client, forge):
    assert client.get(ME, headers=bearer(forge(987654))).status_code == 401


def test_non_numeric_subject_is_rejected(client, forge):
    assert client.get(ME, headers=bearer(forge(1, sub="1 OR 1=1"))).status_code == 401


def test_role_claim_in_the_token_is_ignored(client, forge):
    """A validly signed token claiming 'employer' must not turn a candidate into one."""
    candidate = register(client, "candidate")
    token = forge(candidate.id, role="employer")
    assert client.get(ME, headers=bearer(token)).json()["role"] == "candidate"
    response = client.get("/api/v1/jobs/mine", headers=bearer(token))
    assert response.status_code == 403


def test_logged_out_token_stays_dead(client):
    account = register(client, "employer")
    account.post("/api/v1/auth/logout")
    assert account.get("/api/v1/jobs/mine").status_code == 401


def test_passwords_are_stored_as_argon2_hashes(client, session):
    register(client, "candidate", "hashcheck@example.com")
    user = session.execute(select(User).where(User.email == "hashcheck@example.com")).scalar_one()
    assert user.password_hash.startswith("$argon2id$")
    assert PASSWORD not in user.password_hash


def test_very_long_passwords_are_rejected_before_hashing(client):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "long@example.com", "password": "a" * 5000, "role": "candidate"},
    )
    assert response.status_code == 422


def test_login_errors_do_not_reveal_which_part_was_wrong(client):
    register(client, "candidate", "real@example.com")
    wrong_pw = client.post(
        "/api/v1/auth/login", json={"email": "real@example.com", "password": "x" * 12}
    )
    no_user = client.post(
        "/api/v1/auth/login", json={"email": "ghost@example.com", "password": "x" * 12}
    )
    assert wrong_pw.json() == no_user.json()
    assert wrong_pw.status_code == no_user.status_code == 401


def test_app_will_not_start_without_a_strong_secret(monkeypatch):
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, jwt_secret="too-short")


def test_wildcard_cors_origin_is_refused():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, jwt_secret="x" * 40, cors_origins="*")
