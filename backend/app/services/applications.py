"""Applying to jobs, and the employer's view of who applied."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import Conflict, NotFound, Unprocessable
from app.models import User
from app.models.enums import ApplicationStatus, JobStatus
from app.repositories import applications as repo
from app.repositories import candidates as candidate_repo
from app.repositories import jobs as job_repo
from app.repositories.reference import get_catalog
from app.schemas.application import ApplicantOut, ApplicationOut, JobRef
from app.schemas.common import Page
from app.services import jobs as job_service
from app.services import mappers
from app.services.matching.scoring import score_match, sort_key
from app.services.pagination import make_page, slice_page

NOT_FOUND = "Application not found."
ALREADY_APPLIED = "You have already applied to this job."


def _to_out(row) -> ApplicationOut:
    return ApplicationOut(
        id=row.id,
        job=JobRef(id=row.job_id, title=row.title, company=row.company, status=row.job_status),
        status=row.status,
        cover_note=row.cover_note,
        created_at=row.created_at,
        conversation_id=row.conversation_id,
    )


def apply(db: Session, user: User, job_id: int, cover_note: str) -> ApplicationOut:
    profile_id = candidate_repo.id_for_user(db, user.id)
    if profile_id is None:
        raise Unprocessable("Create your profile before applying.")
    job = job_repo.get(db, job_id)
    if job is None or job.status != JobStatus.OPEN.value:
        raise NotFound(job_service.JOB_NOT_FOUND)

    existing = repo.find(db, job_id, profile_id)
    if existing is None:
        try:
            existing = repo.create(db, job_id, profile_id, cover_note)
        except IntegrityError as exc:  # two requests at once: the unique constraint decides
            db.rollback()
            raise Conflict(ALREADY_APPLIED) from exc
    elif existing.status == ApplicationStatus.WITHDRAWN.value:
        repo.reopen(db, existing, cover_note)
    else:
        raise Conflict(ALREADY_APPLIED)
    return _to_out(repo.with_job(db, existing.id))


def list_mine(db: Session, user: User, page: int, page_size: int) -> Page[ApplicationOut]:
    profile_id = candidate_repo.id_for_user(db, user.id)
    if profile_id is None:
        return make_page([], page, page_size, 0)
    rows, total = repo.list_for_candidate(db, profile_id, page, page_size)
    return make_page([_to_out(row) for row in rows], page, page_size, total)


def withdraw(db: Session, user: User, application_id: int) -> ApplicationOut:
    profile_id = candidate_repo.id_for_user(db, user.id)
    application = repo.get(db, application_id)
    if application is None or application.candidate_id != profile_id:
        raise NotFound(NOT_FOUND)
    if application.status == ApplicationStatus.REJECTED.value:
        # Otherwise withdrawing and applying again would undo the employer's decision.
        raise Conflict("The employer has already closed this application.")
    repo.set_status(db, application, ApplicationStatus.WITHDRAWN)
    return _to_out(repo.with_job(db, application_id))


def decide(db: Session, employer: User, application_id: int, status: str) -> ApplicationOut:
    application = repo.get(db, application_id)
    job = job_repo.get(db, application.job_id) if application else None
    if application is None or job is None or job.employer_id != employer.id:
        raise NotFound(NOT_FOUND)
    if application.status == ApplicationStatus.WITHDRAWN.value:
        raise Conflict("The candidate has withdrawn this application.")
    repo.set_status(db, application, ApplicationStatus(status))
    return _to_out(repo.with_job(db, application_id))


def applicants(
    db: Session, employer: User, job_id: int, page: int, page_size: int
) -> Page[ApplicantOut]:
    """Applicants ranked by match score. Not cached: applications change at any moment."""
    job = job_service.get_owned(db, employer, job_id)
    job_profile = mappers.job_profile(job_repo.to_row(job))
    catalog = get_catalog(db)

    limit = get_settings().shortlist_size
    found = repo.live_for_job(db, job_id, limit + 1)
    applications = {row.candidate_id: row for row in found[:limit]}
    scored = []
    for candidate in candidate_repo.load_rows(db, list(applications)):
        view = mappers.candidate_view_from_row(candidate)
        scored.append((candidate, view, score_match(job_profile, view)))
    scored.sort(key=lambda item: sort_key(item[0].id, item[2]))

    items = []
    for candidate, view, result in slice_page(scored, page, page_size):
        row = applications[candidate.id]
        items.append(
            ApplicantOut(
                id=row.id,
                status=row.status,
                cover_note=row.cover_note,
                created_at=row.created_at,
                conversation_id=row.conversation_id,
                candidate=mappers.candidate_card(candidate, catalog),
                match=mappers.match_out(result, job_profile, view, catalog),
            )
        )
    return make_page(items, page, page_size, len(scored), truncated=len(found) > limit)
