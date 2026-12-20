import time

import jwt
import pytest

from app.core.config import get_settings


@pytest.fixture
def forge():
    """Build tokens signed with the real or a wrong key, to simulate attackers."""

    def make(user_id: int, role="candidate", secret=None, **claims) -> str:
        settings = get_settings()
        now = int(time.time())
        payload = {
            "sub": str(user_id),
            "role": role,
            "jti": "forged-token-id",
            "iat": now,
            "exp": now + 600,
            **claims,
        }
        payload = {k: v for k, v in payload.items() if v is not None}
        return jwt.encode(payload, secret or settings.jwt_secret, algorithm="HS256")

    return make


@pytest.fixture
def limits_on(client, monkeypatch):
    """Turn real rate limiting on, with small limits so tests stay fast."""
    settings = get_settings()
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "auth_rate_limit", "5/minute")
    monkeypatch.setattr(settings, "search_rate_limit", "4/minute")
    monkeypatch.setattr(settings, "message_rate_limit", "3/minute")
    monkeypatch.setattr(settings, "login_failures_per_account", 3)
    return settings
