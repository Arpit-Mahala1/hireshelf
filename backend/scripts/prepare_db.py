"""Make sure the configured database exists and is migrated. Run before starting the server.

    python -m scripts.prepare_db

On hosts with an ephemeral disk (Render's free tier) the database file is gone after every
restart. If the file is missing, data/demo.db is copied into place (the Docker image generates
a full-size one at build time; the small committed one serves local runs); then Alembic brings
the schema up to date. Anything users registered earlier is
lost on restart. That is expected on the demo deployment and documented in the README.
"""

import os
import shutil
import sys
from pathlib import Path

from alembic.config import Config
from sqlalchemy.engine import make_url

from alembic import command
from app.core.config import get_settings
from app.core.db import make_engine
from app.repositories.reference import add_missing_skills

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEMO_DB = BACKEND_DIR / "data" / "demo.db"


def database_path(url: str) -> Path:
    parsed = make_url(url)
    if parsed.get_backend_name() != "sqlite" or not parsed.database:
        raise SystemExit("prepare_db only supports file-based SQLite URLs")
    return Path(parsed.database)


def prepare(url: str, demo: Path = DEMO_DB) -> str:
    """Returns "copied" if the demo database was installed, otherwise "existing"."""
    target = database_path(url)
    outcome = "existing"
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        if demo.exists():
            shutil.copyfile(demo, target)
            outcome = "copied"
    os.environ["DATABASE_URL"] = url  # alembic/env.py reads it from the environment
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(config, "head")
    engine = make_engine(url)
    with engine.begin() as conn:
        add_missing_skills(conn)  # an older database gets the skills added since it was made
    engine.dispose()
    return outcome


def main() -> int:
    url = get_settings().database_url
    outcome = prepare(url)
    print(f"database ready ({outcome}): {database_path(url)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
