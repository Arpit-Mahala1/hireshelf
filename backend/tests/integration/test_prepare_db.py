"""The start-up step that installs the demo database on hosts with an ephemeral disk."""

import sqlite3

from app.core.security import verify_password
from app.data.skills import SKILLS
from scripts.prepare_db import DEMO_DB, prepare


def count(path, table):
    with sqlite3.connect(path) as connection:
        return connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]  # noqa: S608


def test_missing_database_is_replaced_by_the_demo_copy(tmp_path, monkeypatch):
    target = tmp_path / "nested" / "live.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{target}")
    assert prepare(f"sqlite:///{target}") == "copied"
    assert count(target, "candidate_profiles") == 2001  # 2,000 generated plus the demo candidate
    assert count(target, "jobs") == 506  # 500 generated plus the demo employer's six


def test_existing_database_is_left_alone(tmp_path):
    target = tmp_path / "live.db"
    url = f"sqlite:///{target}"
    prepare(url)
    with sqlite3.connect(target) as connection:
        connection.execute("DELETE FROM job_skills")
    assert prepare(url) == "existing"
    assert count(target, "job_skills") == 0


def test_missing_demo_file_still_yields_a_migrated_empty_database(tmp_path):
    target = tmp_path / "fresh.db"
    assert prepare(f"sqlite:///{target}", demo=tmp_path / "absent.db") == "existing"
    assert count(target, "users") == 0


def test_committed_demo_database_has_the_two_documented_logins():
    with sqlite3.connect(DEMO_DB) as connection:
        rows = dict(
            connection.execute(
                "SELECT email, password_hash FROM users WHERE email LIKE 'demo.%'"
            ).fetchall()
        )
    assert verify_password("demo-candidate-2026", rows["demo.candidate@example.com"])
    assert verify_password("demo-employer-2026", rows["demo.employer@example.com"])
    with sqlite3.connect(DEMO_DB) as connection:
        real = connection.execute(
            "SELECT COUNT(*) FROM users WHERE password_hash != '!'"
        ).fetchone()[0]
    assert real == 2


def test_an_older_database_gains_new_skills_without_losing_data(tmp_path):
    target = tmp_path / "old.db"
    url = f"sqlite:///{target}"
    prepare(url)
    cobol = "(SELECT id FROM skills WHERE name = 'COBOL')"
    with sqlite3.connect(target) as connection:  # make it look like it predates one skill
        connection.execute(f"DELETE FROM candidate_skills WHERE skill_id = {cobol}")  # noqa: S608
        connection.execute(f"DELETE FROM job_skills WHERE skill_id = {cobol}")  # noqa: S608
        connection.execute("DELETE FROM skills WHERE name = 'COBOL'")
    links = count(target, "candidate_skills")
    prepare(url)
    assert count(target, "skills") == len(SKILLS)
    assert count(target, "candidate_skills") == links
