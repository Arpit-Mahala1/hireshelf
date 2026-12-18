"""Engine and session setup. SQLite runs in WAL mode with foreign keys enforced."""

from collections.abc import Iterator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

PRAGMAS = (
    "PRAGMA journal_mode=WAL",  # readers do not block the single writer
    "PRAGMA foreign_keys=ON",  # SQLite ignores FK constraints unless asked
    "PRAGMA synchronous=NORMAL",  # safe with WAL, avoids an fsync per commit
    "PRAGMA busy_timeout=5000",  # wait for the write lock instead of failing at once
    "PRAGMA temp_store=MEMORY",
    "PRAGMA cache_size=-65536",  # 64 MB page cache per connection
)


def make_engine(url: str) -> Engine:
    engine = create_engine(url, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _apply_pragmas(dbapi_connection, _record) -> None:
        cursor = dbapi_connection.cursor()
        for pragma in PRAGMAS:
            cursor.execute(pragma)
        cursor.close()

    return engine


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def init_engine(url: str | None = None) -> Engine:
    """Create the process-wide engine. Called once at startup, and by tests with a temp DB."""
    global _engine, _session_factory
    _engine = make_engine(url or get_settings().database_url)
    _session_factory = sessionmaker(_engine, expire_on_commit=False)
    return _engine


def get_engine() -> Engine:
    return _engine or init_engine()


def get_db() -> Iterator[Session]:
    if _session_factory is None:
        init_engine()
    if _session_factory is None:  # unreachable, keeps the type checker honest
        raise RuntimeError("Database engine was not initialised")
    with _session_factory() as session:
        yield session
