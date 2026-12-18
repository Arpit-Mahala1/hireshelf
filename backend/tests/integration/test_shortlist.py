"""The SQL shortlist must give exactly the ranking that scoring every row in Python would.

Rule under test: a result must share at least one required skill with the job. Within that
rule, the first N rows of a brute-force ranking (score every row, sort with the production
tie-break) must equal what the shortlist query returns for limit N.
"""

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.models import CandidateProfile, Job
from app.repositories import candidates as candidate_repo
from app.repositories import jobs as job_repo
from app.repositories import shortlists
from app.repositories.shortlists import JobFilters, SearcherTraits
from app.services import mappers
from app.services.matching.scoring import CandidateProfileView, score_match
from app.services.matching.service import rank_candidates, rank_jobs
from tests.factories import populate


@pytest.fixture
def dataset(engine):
    return populate(engine, candidates=700, jobs=500, seed=11)


def scored_pairs(items) -> list[tuple[int, int]]:
    return [(row.id, result.score) for row, _, result in items]


def brute_force_candidates(session, job_row):
    profile = mappers.job_profile(job_row)
    ids = list(session.execute(select(CandidateProfile.id)).scalars())
    scored = []
    for row in candidate_repo.load_rows(session, ids):
        result = score_match(profile, mappers.candidate_view_from_row(row))
        if result.matched_required:
            scored.append((row.id, result.score, len(result.matched_required)))
    scored.sort(key=lambda item: (-item[1], -item[2], item[0]))
    return [(i, s) for i, s, _ in scored]


def brute_force_jobs(session, searcher, filters=JobFilters()):
    stmt = select(Job.id).where(Job.status == "open")
    if filters.job_type:
        stmt = stmt.where(Job.job_type == filters.job_type)
    ids = list(session.execute(stmt).scalars())
    scored = []
    for row in job_repo.load_rows(session, ids):
        result = score_match(mappers.job_profile(row), searcher)
        if result.matched_required:
            scored.append((row.id, result.score, len(result.matched_required)))
    scored.sort(key=lambda item: (-item[1], -item[2], item[0]))
    return [(i, s) for i, s, _ in scored]


def busiest_job(session, dataset):
    best = None
    for job_id in dataset["job_ids"][:12]:
        row = job_repo.load_rows(session, [job_id])[0]
        count = len(brute_force_candidates(session, row))
        if best is None or count > best[1]:
            best = (row, count)
    return best


def make_searcher(dataset, skill_count=6):
    skills = frozenset(dataset["skill_pool"][:skill_count])
    return CandidateProfileView(
        skills, experience=2.0, location_ids=frozenset({1, 2}), job_type_pref="either"
    )


def test_candidate_shortlist_equals_brute_force_with_and_without_a_cut(
    session, dataset, monkeypatch
):
    job_row, matching = busiest_job(session, dataset)
    assert matching > 300  # busy enough that a cut of 300 really drops rows
    expected = brute_force_candidates(session, job_row)

    uncut = rank_candidates(session, job_row)
    assert not uncut.truncated
    assert scored_pairs(uncut.items) == expected

    monkeypatch.setattr(get_settings(), "shortlist_size", 300)
    cut = rank_candidates(session, job_row)
    assert cut.truncated and len(cut.items) == 300
    assert scored_pairs(cut.items) == expected[:300]


def test_job_shortlist_equals_brute_force_with_and_without_a_cut(session, dataset, monkeypatch):
    searcher = make_searcher(dataset)
    skill_ids = sorted(searcher.skills)
    expected = brute_force_jobs(session, searcher)
    assert len(expected) > 100

    uncut = rank_jobs(session, searcher, skill_ids, JobFilters())
    assert not uncut.truncated
    assert scored_pairs(uncut.items) == expected

    monkeypatch.setattr(get_settings(), "shortlist_size", 100)
    cut = rank_jobs(session, searcher, skill_ids, JobFilters())
    assert cut.truncated and len(cut.items) == 100
    assert scored_pairs(cut.items) == expected[:100]


def test_job_shortlist_with_filters_equals_brute_force(session, dataset, monkeypatch):
    searcher = make_searcher(dataset)
    filters = JobFilters(job_type="internship")
    expected = brute_force_jobs(session, searcher, filters)
    monkeypatch.setattr(get_settings(), "shortlist_size", 40)
    cut = rank_jobs(session, searcher, sorted(searcher.skills), filters)
    assert scored_pairs(cut.items) == expected[:40]


def test_sql_score_matches_python_score_for_every_job(session, dataset):
    searcher = make_searcher(dataset)
    traits = SearcherTraits(searcher.experience, searcher.location_ids, searcher.job_type_pref)
    score, _ = shortlists.job_score_expressions(traits)
    stmt = shortlists.jobs_for_candidate_statement(
        sorted(searcher.skills), traits, JobFilters(), None
    )
    stmt = stmt.with_only_columns(Job.id, score)
    sql_scores = dict(session.execute(stmt).all())
    assert len(sql_scores) > 100
    rows = job_repo.load_rows(session, list(sql_scores))
    for row in rows:
        python_score = score_match(mappers.job_profile(row), searcher).score
        assert sql_scores[row.id] == python_score, row.id


def test_sql_score_matches_python_score_for_every_candidate(session, dataset):
    job_row, _ = busiest_job(session, dataset)
    sql_scores = dict(session.execute(shortlists.candidate_scores_statement(job_row)).all())
    profile = mappers.job_profile(job_row)
    for row in candidate_repo.load_rows(session, list(sql_scores)):
        view = mappers.candidate_view_from_row(row)
        assert sql_scores[row.id] == score_match(profile, view).score, row.id


def explain_plan(session, statement) -> str:
    compiled = statement.compile(session.get_bind(), compile_kwargs={"literal_binds": True})
    rows = session.connection().exec_driver_sql(f"EXPLAIN QUERY PLAN {compiled}").all()
    return "\n".join(row[3] for row in rows)


def test_candidate_shortlist_starts_from_the_inverted_index(session, dataset):
    job_row, _ = busiest_job(session, dataset)
    plan = explain_plan(session, shortlists.candidates_for_job_statement(job_row, 1000))
    assert "ix_candidate_skills_skill_candidate" in plan
    assert "SCAN candidate_skills" not in plan
    assert "SCAN candidate_profiles" not in plan


def test_job_shortlist_starts_from_the_inverted_index(session, dataset):
    traits = SearcherTraits(2.0, frozenset({1}), "either")
    stmt = shortlists.jobs_for_candidate_statement(
        dataset["skill_pool"][:6], traits, JobFilters(), 1000
    )
    plan = explain_plan(session, stmt)
    assert "ix_job_skills_skill_job_required" in plan
    assert "SCAN job_skills" not in plan
