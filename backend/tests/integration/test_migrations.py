"""The Alembic migration and the SQLAlchemy models must describe the same schema."""

from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import inspect

from alembic import command
from app.core.db import make_engine
from app.models import Base

BACKEND = Path(__file__).resolve().parents[2]


def migrate(url: str, monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    command.upgrade(config, "head")


def test_migration_matches_models(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migrated.db'}"
    migrate(url, monkeypatch)
    engine = make_engine(url)
    with engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        assert compare_metadata(context, Base.metadata) == []
    engine.dispose()


def test_inverted_indexes_exist(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migrated.db'}"
    migrate(url, monkeypatch)
    engine = make_engine(url)
    inspector = inspect(engine)
    candidate_cols = [i["column_names"] for i in inspector.get_indexes("candidate_skills")]
    job_cols = [i["column_names"] for i in inspector.get_indexes("job_skills")]
    assert ["skill_id", "candidate_id"] in candidate_cols
    assert ["skill_id", "job_id", "is_required"] in job_cols
    engine.dispose()


def test_sqlite_pragmas_are_applied(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'pragmas.db'}")
    with engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
    engine.dispose()
