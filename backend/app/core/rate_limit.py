"""In-memory rate limiting and login lockout.

Limits are per process: with several workers each keeps its own counters, so the effective
limit is workers x limit. For one small instance that is fine. A shared store such as Redis
is the production answer (docs/DECISIONS.md).
"""

import threading
import time
from collections import defaultdict, deque

from fastapi import Request

from app.core.config import get_settings
from app.core.errors import TooManyRequests

UNITS = {"second": 1, "minute": 60, "hour": 3600}
PRUNE_EVERY = 5000  # checks between sweeps of idle keys


def parse_limit(spec: str) -> tuple[int, int]:
    """'10/minute' -> (10, 60)."""
    count, _, unit = spec.partition("/")
    return int(count), UNITS[unit.strip()]


def client_ip(request: Request) -> str:
    """The caller's IP, honouring X-Forwarded-For only for the configured number of proxies.

    Each trusted proxy appends the address it received the request from, so the real client
    is the n-th entry from the right. Anything a client put further left is ignored, which
    stops it from spoofing its way around a limit.
    """
    proxies = get_settings().trusted_proxy_count
    if proxies:
        forwarded = request.headers.get("x-forwarded-for", "")
        parts = [part.strip() for part in forwarded.split(",") if part.strip()]
        if len(parts) >= proxies:
            return parts[-proxies]
    return request.client.host if request.client else "unknown"


class SlidingWindow:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._checks = 0

    def check(self, key: str, limit: int, window: int, now: float | None = None) -> int:
        """Record a hit. Returns 0 if allowed, otherwise seconds until a slot frees up."""
        now = time.monotonic() if now is None else now
        with self._lock:
            self._checks += 1
            if self._checks % PRUNE_EVERY == 0:
                self._prune(now, window)
            hits = self._hits[key]
            while hits and hits[0] <= now - window:
                hits.popleft()
            if len(hits) >= limit:
                return max(1, int(hits[0] + window - now) + 1)
            hits.append(now)
            return 0

    def record(self, key: str, window: int) -> int:
        """Record a hit unconditionally and return how many fall inside the window."""
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= now - window:
                hits.popleft()
            hits.append(now)
            return len(hits)

    def _prune(self, now: float, window: int) -> None:
        for key in [k for k, h in self._hits.items() if not h or h[-1] <= now - window]:
            del self._hits[key]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    def reset_key(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)


limiter = SlidingWindow()


def enforce(scope: str, key: str, spec: str) -> None:
    if not get_settings().rate_limit_enabled:
        return
    limit, window = parse_limit(spec)
    retry_after = limiter.check(f"{scope}:{key}", limit, window)
    if retry_after:
        raise TooManyRequests("Too many requests. Please wait a moment and try again.", retry_after)


def limit_auth(request: Request) -> None:
    """Dependency for register and login: limited per client IP."""
    enforce("auth", client_ip(request), get_settings().auth_rate_limit)


class LoginGuard:
    """Locks an account for a while after repeated wrong passwords.

    Tradeoff: someone who knows an email can lock that account out for the lockout period.
    That is accepted because the alternative is unlimited guessing against one account from
    many IPs, which the per-IP limit alone cannot stop.
    """

    def __init__(self) -> None:
        self._failures = SlidingWindow()
        self._lock = threading.Lock()
        self._locked_until: dict[str, float] = {}

    def check(self, email: str) -> None:
        settings = get_settings()
        if not settings.rate_limit_enabled:
            return
        with self._lock:
            until = self._locked_until.get(email, 0.0)
        remaining = until - time.monotonic()
        if remaining > 0:
            raise TooManyRequests(
                "Too many failed sign-in attempts. Try again later.", int(remaining) + 1
            )

    def record_failure(self, email: str) -> None:
        settings = get_settings()
        if not settings.rate_limit_enabled:
            return
        failures = self._failures.record(email, settings.login_lockout_seconds)
        if failures >= settings.login_failures_per_account:
            with self._lock:
                self._locked_until[email] = time.monotonic() + settings.login_lockout_seconds

    def clear(self, email: str) -> None:
        with self._lock:
            self._locked_until.pop(email, None)
        self._failures.reset_key(email)

    def reset(self) -> None:
        self._failures.reset()
        with self._lock:
            self._locked_until.clear()


login_guard = LoginGuard()


def reset_all() -> None:
    limiter.reset()
    login_guard.reset()
