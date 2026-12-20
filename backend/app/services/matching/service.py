"""Orchestrates shortlist (SQL) -> score (Python) -> sort -> paginate, with caching.

Ranked lists are cached per search so that paging through results does not re-run the
shortlist query. Writes invalidate them (see services/candidates.py and services/jobs.py).
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.cache import get_cache
from app.core.config import get_settings
from app.core.errors import NotFound, Unprocessable
from app.models import Job, User
from app.repositories import applications as application_repo
from app.repositories import candidates as candidate_repo
from app.repositories import jobs as job_repo
from app.repositories import shortlists
from app.repositories.reference import get_catalog
from app.repositories.rows import CandidateRow, JobRow
from app.repositories.shortlists import JobFilters, SearcherTraits
from app.schemas.common import Page
from app.schemas.match import ApplicationState, CandidateMatch, JobDetail, JobMatch
from app.services import candidates as candidate_service
from app.services import jobs as job_service
from app.services import mappers
from app.services.matching.scoring import (
    CandidateProfileView,
    JobProfile,
    MatchResult,
    score_match,
    sort_key,
)
from app.services.pagination import make_page, slice_page

JOB_NOT_FOUND = "Job not found."


@dataclass(frozen=True)
class RankedJobs:
    items: tuple[tuple[JobRow, JobProfile, MatchResult], ...]
    truncated: bool


@dataclass(frozen=True)
class RankedCandidates:
    items: tuple[tuple[CandidateRow, CandidateProfileView, MatchResult], ...]
    truncated: bool


def rank_jobs(
    db: Session, candidate: CandidateProfileView, skill_ids: list[int], filters: JobFilters
) -> RankedJobs:
    limit = get_settings().shortlist_size
    traits = SearcherTraits(candidate.experience, candidate.location_ids, candidate.job_type_pref)
    ids = shortlists.jobs_for_candidate(db, skill_ids, traits, filters, limit + 1)
    rows = job_repo.load_rows(db, ids[:limit])
    searcher = CandidateProfileView(
        skills=frozenset(skill_ids),
        experience=candidate.experience,
        location_ids=candidate.location_ids,
        job_type_pref=candidate.job_type_pref,
    )
    scored = []
    for row in rows:
        profile = mappers.job_profile(row)
        scored.append((row, profile, score_match(profile, searcher)))
    scored.sort(key=lambda item: sort_key(item[0].id, item[2]))
    return RankedJobs(tuple(scored), truncated=len(ids) > limit)


def rank_candidates(db: Session, job: JobRow) -> RankedCandidates:
    limit = get_settings().shortlist_size
    ids = shortlists.candidates_for_job(db, job, limit + 1)
    rows = candidate_repo.load_rows(db, ids[:limit])
    profile = mappers.job_profile(job)
    scored = []
    for row in rows:
        view = mappers.candidate_view_from_row(row)
        scored.append((row, view, score_match(profile, view)))
    scored.sort(key=lambda item: sort_key(item[0].id, item[2]))
    return RankedCandidates(tuple(scored), truncated=len(ids) > limit)


def search_jobs(
    db: Session,
    user: User,
    skill_names: list[str] | None,
    filters: JobFilters,
    page: int,
    page_size: int,
) -> Page[JobMatch]:
    profile = candidate_service.require_profile(db, user)
    catalog = get_catalog(db)
    if skill_names:
        skill_ids = sorted(set(catalog.resolve_skills(skill_names)))
    else:
        skill_ids = sorted(s.skill_id for s in profile.skills)
    if not skill_ids:
        raise Unprocessable("Add skills to your profile, or pick skills to search by.")

    view = mappers.candidate_view_from_profile(profile)
    key = ("jobsearch", user.id, tuple(skill_ids), filters)
    ranked: RankedJobs = get_cache().get_or_compute(
        key, get_settings().cache_ttl_seconds, lambda: rank_jobs(db, view, skill_ids, filters)
    )
    searcher = CandidateProfileView(
        frozenset(skill_ids), view.experience, view.location_ids, view.job_type_pref
    )
    items = [
        JobMatch(
            job=mappers.job_summary(row, catalog),
            match=mappers.match_out(result, job_profile, searcher, catalog),
        )
        for row, job_profile, result in slice_page(ranked.items, page, page_size)
    ]
    return make_page(items, page, page_size, len(ranked.items), ranked.truncated)


def candidates_for_job(
    db: Session, employer: User, job_id: int, page: int, page_size: int
) -> Page[CandidateMatch]:
    job = job_service.get_owned(db, employer, job_id)
    job_row = job_repo.to_row(job)
    catalog = get_catalog(db)
    ranked: RankedCandidates = get_cache().get_or_compute(
        ("candrank", job_id),
        get_settings().cache_ttl_seconds,
        lambda: rank_candidates(db, job_row),
    )
    job_profile = mappers.job_profile(job_row)
    items = [
        CandidateMatch(
            candidate=mappers.candidate_card(row, catalog),
            match=mappers.match_out(result, job_profile, view, catalog),
        )
        for row, view, result in slice_page(ranked.items, page, page_size)
    ]
    return make_page(items, page, page_size, len(ranked.items), ranked.truncated)


def job_detail(db: Session, user: User, job_id: int) -> JobDetail:
    """Any signed-in user may view an open job. Closed jobs are visible to their owner only."""
    job: Job | None = job_repo.get(db, job_id)
    is_owner = job is not None and job.employer_id == user.id
    if job is None or (job.status != "open" and not is_owner):
        raise NotFound(JOB_NOT_FOUND)

    catalog = get_catalog(db)
    row = job_repo.to_row(job)
    detail = JobDetail(job=mappers.job_out(job, row, catalog))
    if user.role == "candidate":
        profile = candidate_repo.get_by_user_id(db, user.id)
        if profile is not None:
            view = mappers.candidate_view_from_profile(profile)
            job_profile = mappers.job_profile(row)
            detail.match = mappers.match_out(
                score_match(job_profile, view), job_profile, view, catalog
            )
            if found := application_repo.state_for(db, job_id, profile.id):
                detail.application = ApplicationState(**found)
    return detail
