"""Shared fixtures. Each test gets its own copy of a pre-seeded SQLite file."""

import os
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest

# Settings must exist before the app modules read them.
os.environ.setdefault("JWT_SECRET", "test-secret-test-secret-test-secret-123456")
os.environ.setdefault("ARGON2_TIME_COST", "1")
os.environ.setdefault("ARGON2_MEMORY_KIB", "1024")
os.environ.setdefault("ARGON2_PARALLELISM", "1")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import insert  # noqa: E402

from app.core import db as db_module  # noqa: E402
from app.core import rate_limit  # noqa: E402
from app.core.cache import get_cache  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.data.locations import LOCATIONS  # noqa: E402
from app.data.skills import SKILLS  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base, Location, Skill  # noqa: E402
from app.repositories.reference import slugify  # noqa: E402


@pytest.fixture(scope="session")
def template_db(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("template") / "template.db"
    engine = db_module.make_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(insert(Skill), [{"name": s, "slug": slugify(s)} for s in SKILLS])
        conn.execute(
            insert(Location),
            [{"city": c, "region": r, "country": k} for c, r, k in LOCATIONS],
        )
    engine.dispose()
    return path


@pytest.fixture
def db_path(template_db: Path, tmp_path: Path) -> Path:
    target = tmp_path / "test.db"
    shutil.copy(template_db, target)
    return target


@pytest.fixture
def engine(db_path: Path) -> Iterator:
    get_cache().clear()
    rate_limit.reset_all()
    eng = db_module.init_engine(f"sqlite:///{db_path}")
    yield eng
    eng.dispose()
    get_cache().clear()


@pytest.fixture
def session(engine) -> Iterator:
    gen = db_module.get_db()
    yield next(gen)
    gen.close()


@pytest.fixture
def client(engine) -> Iterator[TestClient]:
    get_settings.cache_clear()
    with TestClient(create_app(), raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def skill_ids(session) -> dict[str, int]:
    from sqlalchemy import select

    return {name: sid for sid, name in session.execute(select(Skill.id, Skill.name))}


@pytest.fixture
def count_queries(engine):
    """Context manager that records every SQL statement the engine executes."""
    from contextlib import contextmanager

    from sqlalchemy import event

    @contextmanager
    def counting():
        statements: list[str] = []

        def record(_conn, _cursor, statement, _params, _context, _many):
            statements.append(statement)

        event.listen(engine, "before_cursor_execute", record)
        try:
            yield statements
        finally:
            event.remove(engine, "before_cursor_execute", record)

    return counting
