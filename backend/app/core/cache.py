"""Small in-process TTL cache with a size cap.

Tradeoff: it is per process and lost on restart, so each worker warms its own copy and
workers can briefly disagree. That is fine for ranked search results and reference data that
may be a minute stale. With several instances you would use Redis instead (docs/DECISIONS.md).
Writes invalidate the affected keys so users do not see their own edits lag behind.
"""

import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from typing import Any

from app.core.config import get_settings


class TTLCache:
    def __init__(self, max_entries: int) -> None:
        self._max_entries = max_entries
        self._data: OrderedDict[tuple, tuple[float, Any]] = OrderedDict()
        self._lock = threading.Lock()

    def get_or_compute(self, key: tuple, ttl_seconds: float, compute: Callable[[], Any]) -> Any:
        now = time.monotonic()
        with self._lock:
            entry = self._data.get(key)
            if entry and entry[0] > now:
                self._data.move_to_end(key)
                return entry[1]
        value = compute()  # outside the lock so a slow query never blocks other keys
        with self._lock:
            self._data[key] = (time.monotonic() + ttl_seconds, value)
            self._data.move_to_end(key)
            while len(self._data) > self._max_entries:
                self._data.popitem(last=False)
        return value

    def invalidate_prefix(self, prefix: tuple) -> None:
        with self._lock:
            for key in [k for k in self._data if k[: len(prefix)] == prefix]:
                del self._data[key]

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


_cache: TTLCache | None = None


def get_cache() -> TTLCache:
    global _cache
    if _cache is None:
        _cache = TTLCache(get_settings().cache_max_entries)
    return _cache
