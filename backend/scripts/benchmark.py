"""Measure the matching queries against a seeded database and print Markdown for the docs.

    python -m scripts.benchmark --db data/full.db

Reports: EXPLAIN QUERY PLAN for the main queries, shortlist and end-to-end timings, and two
"before" baselines: scoring every row in Python, and running the shortlist with the inverted
index dropped.
"""

import argparse
import os
import random
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("JWT_SECRET", "benchmark-script-never-signs-tokens-0123456789")

from sqlalchemy import select, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.db import make_engine  # noqa: E402
from app.models import CandidateLocation, CandidateProfile, CandidateSkill, Job  # noqa: E402
from app.repositories import jobs as job_repo  # noqa: E402
from app.repositories import shortlists  # noqa: E402
from app.repositories.rows import CandidateRow  # noqa: E402
from app.repositories.shortlists import JobFilters, SearcherTraits  # noqa: E402
from app.services import mappers  # noqa: E402
from app.services.matching.scoring import score_match  # noqa: E402
from app.services.matching.service import rank_candidates, rank_jobs  # noqa: E402

REPEATS = 25


def timed(fn) -> float:
    start = time.perf_counter()
    fn()
    return (time.perf_counter() - start) * 1000


def summarize(samples: list[float]) -> str:
    ordered = sorted(samples)
    p95 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))]
    return f"{statistics.median(ordered):.1f} | {p95:.1f} | {max(ordered):.1f}"


def plan(session: Session, statement) -> str:
    compiled = statement.compile(session.get_bind(), compile_kwargs={"literal_binds": True})
    rows = session.connection().exec_driver_sql(f"EXPLAIN QUERY PLAN {compiled}").all()
    return "\n".join(row[3] for row in rows)


def load_every_candidate(session: Session) -> list[CandidateRow]:
    skills: dict[int, dict[int, float | None]] = {}
    for cid, sid, years in session.execute(
        select(CandidateSkill.candidate_id, CandidateSkill.skill_id, CandidateSkill.years)
    ):
        skills.setdefault(cid, {})[sid] = years
    places: dict[int, set[int]] = {}
    for cid, lid in session.execute(
        select(CandidateLocation.candidate_id, CandidateLocation.location_id)
    ):
        places.setdefault(cid, set()).add(lid)
    return [
        CandidateRow(
            p.id,
            p.full_name,
            p.total_experience_years,
            p.job_type_pref,
            skills.get(p.id, {}),
            frozenset(places.get(p.id, ())),
        )
        for p in session.execute(
            select(
                CandidateProfile.id,
                CandidateProfile.full_name,
                CandidateProfile.total_experience_years,
                CandidateProfile.job_type_pref,
            )
        )
    ]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    rng = random.Random(args.seed)

    engine = make_engine(f"sqlite:///{Path(args.db).resolve()}")
    session = Session(engine)
    limit = get_settings().shortlist_size

    n_candidates = session.scalar(select(text("count(*)")).select_from(CandidateProfile))
    n_jobs = session.scalar(select(text("count(*)")).select_from(Job))
    open_jobs = list(session.execute(select(Job.id).where(Job.status == "open")).scalars())
    job_sample = rng.sample(open_jobs, REPEATS)
    candidate_sample = rng.sample(range(1, n_candidates + 1), REPEATS)

    print(
        f"## Dataset\n\n{n_candidates:,} candidates, {n_jobs:,} jobs, shortlist size {limit:,}.\n"
    )

    job_rows = job_repo.load_rows(session, job_sample)
    print("## Query plans\n")
    print("Candidates for a job (employer ranking):\n\n```text")
    print(plan(session, shortlists.candidates_for_job_statement(job_rows[0], limit + 1)))
    print("```\n")
    searcher_row = rng_candidate_rows(session, candidate_sample[:1])[0]
    traits = SearcherTraits(
        searcher_row.experience, searcher_row.location_ids, searcher_row.job_type_pref
    )
    stmt = shortlists.jobs_for_candidate_statement(
        sorted(searcher_row.skills), traits, JobFilters(), limit + 1
    )
    print("Jobs for a candidate (job search):\n\n```text")
    print(plan(session, stmt))
    print("```\n")

    # Shortlist query alone, then the whole ranking (shortlist + load rows + score).
    short_c = [
        timed(lambda r=r: shortlists.candidates_for_job(session, r, limit + 1)) for r in job_rows
    ]
    rank_c = [timed(lambda r=r: rank_candidates(session, r)) for r in job_rows]
    cand_rows = rng_candidate_rows(session, candidate_sample)
    views = [mappers.candidate_view_from_row(r) for r in cand_rows]
    short_j, rank_j = [], []
    for view in views:
        ids = sorted(view.skills)
        traits_j = SearcherTraits(view.experience, view.location_ids, view.job_type_pref)

        def shortlist_only(ids=ids, traits_j=traits_j):
            shortlists.jobs_for_candidate(session, ids, traits_j, JobFilters(), limit + 1)

        short_j.append(timed(shortlist_only))
        rank_j.append(timed(lambda ids=ids, view=view: rank_jobs(session, view, ids, JobFilters())))

    print(f"## Timings ({REPEATS} random inputs each, milliseconds)\n")
    print("| Operation | p50 | p95 | max |\n|---|---|---|---|")
    print(f"| Candidates for a job: shortlist query | {summarize(short_c)} |")
    print(f"| Candidates for a job: full ranking (shortlist, load, score) | {summarize(rank_c)} |")
    print(f"| Jobs for a candidate: shortlist query | {summarize(short_j)} |")
    print(
        f"| Jobs for a candidate: full ranking (shortlist, load, score) | {summarize(rank_j)} |\n"
    )

    # Baseline 1: no shortlist, score every candidate in Python.
    brute = []
    for row in job_rows[:3]:

        def run(row=row):
            profile = mappers.job_profile(row)
            for cand in load_every_candidate(session):
                score_match(profile, mappers.candidate_view_from_row(cand))

        brute.append(timed(run))
    print("## Before and after\n")
    print("| Approach (candidates for one job) | Time |\n|---|---|")
    print(
        f"| Score every candidate in Python (no shortlist), median of 3 | {statistics.median(brute):,.0f} ms |"
    )
    print(f"| SQL shortlist, then score the shortlist (p50) | {statistics.median(rank_c):.1f} ms |")

    # Baseline 2: same shortlist, inverted index dropped (on a copy so the real DB is untouched).
    copy_dir = Path(tempfile.mkdtemp())
    copy = copy_dir / "no_index.db"
    shutil.copy(args.db, copy)
    bare = make_engine(f"sqlite:///{copy}")
    with bare.begin() as conn:
        conn.execute(text("DROP INDEX ix_candidate_skills_skill_candidate"))
        conn.execute(text("ANALYZE"))
    bare_session = Session(bare)
    no_index = [
        timed(lambda r=r: shortlists.candidates_for_job(bare_session, r, limit + 1))
        for r in job_rows[:5]
    ]
    print(
        f"| Shortlist query with the inverted index dropped (p50 of 5) | {statistics.median(no_index):.1f} ms |"
    )
    print(
        f"| Shortlist query with the inverted index (p50) | {statistics.median(short_c):.1f} ms |\n"
    )
    print("Plan without the index:\n\n```text")
    print(plan(bare_session, shortlists.candidates_for_job_statement(job_rows[0], limit + 1)))
    print("```")
    bare_session.close()
    bare.dispose()
    shutil.rmtree(copy_dir, ignore_errors=True)
    return 0


def rng_candidate_rows(session: Session, ids: list[int]) -> list[CandidateRow]:
    from app.repositories import candidates as candidate_repo

    return candidate_repo.load_rows(session, ids)


if __name__ == "__main__":
    sys.exit(main())
