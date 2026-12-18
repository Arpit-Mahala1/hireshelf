"""Shortlist queries: the first, cheap stage of matching.

Each query starts from the inverted-index side (join table rows for the skills involved),
aggregates matches per row with GROUP BY, scores every candidate row in SQL with the same
formula as the Python scorer, and returns the ids of the best `limit` rows. The Python stage
then scores and explains only those rows. A row must match at least one required skill to
be listed. See docs/MATCHING.md.
"""

from dataclasses import dataclass

from sqlalchemy import ColumnElement, Select, Subquery, case, exists, func, literal, select
from sqlalchemy.orm import Session

from app.models import CandidateLocation, CandidateProfile, CandidateSkill, Job, JobSkill
from app.models.enums import JobStatus
from app.repositories import sql_score
from app.repositories.rows import JobRow

REQUIRED_MATCHES = func.sum(case((JobSkill.is_required.is_(True), 1), else_=0))
NICE_MATCHES = func.sum(case((JobSkill.is_required.is_(True), 0), else_=1))


@dataclass(frozen=True)
class JobFilters:
    job_type: str | None = None
    location_id: int | None = None
    remote_only: bool = False
    experience: float | None = None  # keep jobs whose min-max range contains this many years


@dataclass(frozen=True)
class SearcherTraits:
    """The candidate-side facts that the non-skill score components depend on."""

    experience: float
    location_ids: frozenset[int]
    job_type_pref: str


def job_score_expressions(
    traits: SearcherTraits,
) -> tuple[ColumnElement[int], ColumnElement[int]]:
    """(score, matched required count) per job, for use inside a GROUP BY Job.id query."""
    required_fit = sql_score.ratio(REQUIRED_MATCHES, func.max(Job.required_count))
    nice_fit = sql_score.ratio(NICE_MATCHES, func.max(Job.nice_count))
    has_nice = func.max(Job.nice_count) > 0
    experience = literal(traits.experience)
    if traits.location_ids:
        location_fit = case(
            (Job.is_remote.is_(True), 1.0),
            (Job.location_id.in_(traits.location_ids), 1.0),
            else_=0.0,
        )
    else:
        location_fit = case((Job.is_remote.is_(True), 1.0), else_=0.5)
    type_fit = case(
        (literal(traits.job_type_pref) == "either", 1.0),
        (Job.job_type == traits.job_type_pref, 1.0),
        else_=0.0,
    )
    score = sql_score.total_score(
        required_fit,
        nice_fit,
        has_nice,
        sql_score.experience_fit(experience, Job.min_exp, Job.max_exp),
        location_fit,
        type_fit,
    )
    return score, REQUIRED_MATCHES


def jobs_for_candidate_statement(
    skill_ids: list[int], traits: SearcherTraits, filters: JobFilters, limit: int | None
) -> Select:
    score, matched_required = job_score_expressions(traits)
    stmt = (
        select(Job.id)
        .join(JobSkill, JobSkill.job_id == Job.id)
        .where(JobSkill.skill_id.in_(skill_ids), Job.status == JobStatus.OPEN.value)
    )
    if filters.job_type:
        stmt = stmt.where(Job.job_type == filters.job_type)
    if filters.location_id:
        stmt = stmt.where(Job.location_id == filters.location_id)
    if filters.remote_only:
        stmt = stmt.where(Job.is_remote.is_(True))
    if filters.experience is not None:
        stmt = stmt.where(Job.min_exp <= filters.experience, Job.max_exp >= filters.experience)
    stmt = (
        stmt.group_by(Job.id)
        .having(matched_required >= 1)
        .order_by(score.desc(), matched_required.desc(), Job.id.asc())
        .limit(limit)
    )
    return stmt


def jobs_for_candidate(
    db: Session, skill_ids: list[int], traits: SearcherTraits, filters: JobFilters, limit: int
) -> list[int]:
    stmt = jobs_for_candidate_statement(skill_ids, traits, filters, limit)
    return list(db.execute(stmt).scalars())


def _candidate_aggregate(job_id: int) -> Subquery:
    """Per-candidate skill match counts, using only the (skill_id, candidate_id) index.

    Aggregating before joining candidate_profiles means the profile is looked up once per
    candidate, not once per matching skill row.
    """
    return (
        select(
            CandidateSkill.candidate_id.label("candidate_id"),
            REQUIRED_MATCHES.label("required"),
            NICE_MATCHES.label("nice"),
        )
        .join(JobSkill, JobSkill.skill_id == CandidateSkill.skill_id)
        .where(JobSkill.job_id == job_id)
        .group_by(CandidateSkill.candidate_id)
        .having(REQUIRED_MATCHES >= 1)
        .subquery("matches")
    )


def _candidate_score(job: JobRow, matches: Subquery) -> ColumnElement[int]:
    required_fit = sql_score.ratio(matches.c.required, len(job.required))
    nice_fit = sql_score.ratio(matches.c.nice, max(len(job.nice), 1))
    if job.is_remote:
        location_fit = literal(1.0)
    else:
        in_place = exists().where(
            CandidateLocation.candidate_id == matches.c.candidate_id,
            CandidateLocation.location_id == job.location_id,
        )
        any_place = exists().where(CandidateLocation.candidate_id == matches.c.candidate_id)
        location_fit = case((in_place, 1.0), (~any_place, 0.5), else_=0.0)
    type_fit = case(
        (CandidateProfile.job_type_pref == "either", 1.0),
        (CandidateProfile.job_type_pref == job.job_type, 1.0),
        else_=0.0,
    )
    return sql_score.total_score(
        required_fit,
        nice_fit,
        literal(bool(job.nice)),
        sql_score.experience_fit(
            CandidateProfile.total_experience_years, literal(job.min_exp), literal(job.max_exp)
        ),
        location_fit,
        type_fit,
    )


def candidate_scores_statement(job: JobRow) -> Select:
    """(candidate_id, score) for every candidate with a required match. Used by tests."""
    matches = _candidate_aggregate(job.id)
    score = _candidate_score(job, matches)
    return select(matches.c.candidate_id, score).join(
        CandidateProfile, CandidateProfile.id == matches.c.candidate_id
    )


def candidates_for_job_statement(job: JobRow, limit: int | None) -> Select:
    matches = _candidate_aggregate(job.id)
    score = _candidate_score(job, matches)
    return (
        select(matches.c.candidate_id)
        .join(CandidateProfile, CandidateProfile.id == matches.c.candidate_id)
        .order_by(score.desc(), matches.c.required.desc(), matches.c.candidate_id.asc())
        .limit(limit)
    )


def candidates_for_job(db: Session, job: JobRow, limit: int) -> list[int]:
    return list(db.execute(candidates_for_job_statement(job, limit)).scalars())
