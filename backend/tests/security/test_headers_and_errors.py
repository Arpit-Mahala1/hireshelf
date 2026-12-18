"""Security headers, CORS and safe error responses."""

from app.core.config import get_settings
from tests.helpers import make_candidate, register

API = "/api/v1"
FRONTEND = "http://localhost:5173"


def test_security_headers_are_on_every_response(client):
    account = register(client, "candidate")
    for response in (
        client.get("/health"),
        account.get(f"{API}/auth/me"),
        client.get(f"{API}/auth/me"),  # 401
        client.get(f"{API}/nope"),  # 404
    ):
        h = response.headers
        assert h["x-content-type-options"] == "nosniff"
        assert h["x-frame-options"] == "DENY"
        assert h["referrer-policy"] == "no-referrer"
        assert h["cache-control"] == "no-store"
        assert "frame-ancestors 'none'" in h["content-security-policy"]
        assert "permissions-policy" in h


def test_hsts_is_sent_in_production(client, monkeypatch):
    assert "strict-transport-security" not in client.get("/health").headers
    monkeypatch.setattr(get_settings(), "app_env", "production")
    assert "max-age=" in client.get("/health").headers["strict-transport-security"]


def test_api_docs_get_a_looser_csp_than_the_api(client):
    docs = client.get("/docs").headers["content-security-policy"]
    api = client.get("/health").headers["content-security-policy"]
    assert "cdn.jsdelivr.net" in docs
    assert "cdn.jsdelivr.net" not in api


def test_cors_allows_only_the_configured_origin(client):
    allowed = client.get("/health", headers={"Origin": FRONTEND})
    assert allowed.headers["access-control-allow-origin"] == FRONTEND
    assert "access-control-allow-credentials" not in allowed.headers
    evil = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in evil.headers


def test_cors_preflight_from_another_origin_is_refused(client):
    preflight = client.options(
        f"{API}/jobs",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert preflight.status_code == 400
    assert "access-control-allow-origin" not in preflight.headers


def test_cors_preflight_from_the_frontend_is_accepted(client):
    preflight = client.options(
        f"{API}/jobs",
        headers={
            "Origin": FRONTEND,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == FRONTEND
    assert "*" not in preflight.headers["access-control-allow-headers"]


def test_unexpected_errors_return_a_generic_message_without_internals(client, monkeypatch):
    secret = "secret internal detail /etc/passwd sqlite3.OperationalError"
    account = make_candidate(client)

    def explode(*_args, **_kwargs):
        raise RuntimeError(secret)

    monkeypatch.setattr("app.services.candidates.get_profile", explode)
    response = account.get(f"{API}/candidates/me")
    assert response.status_code == 500
    assert response.json() == {
        "error": {"code": "server_error", "message": "Something went wrong on our side."}
    }
    for leaked in ("Traceback", "RuntimeError", "passwd", "sqlite3", ".py"):
        assert leaked not in response.text


def test_validation_errors_use_the_standard_shape(client):
    response = client.post(f"{API}/auth/register", json={"email": "bad", "password": "x"})
    body = response.json()["error"]
    assert response.status_code == 422 and body["code"] == "validation_error"
    assert {"field", "message"} <= set(body["fields"][0])
    assert "input" not in str(body) and "ctx" not in str(body)


def test_openapi_schema_does_not_leak_secrets(client):
    schema = client.get("/openapi.json").text
    assert get_settings().jwt_secret not in schema
