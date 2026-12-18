from types import SimpleNamespace

from sqlalchemy.orm import Session

from app.core.cache import get_cache
from app.core.errors import NotFound, Unprocessable
from app.models import Job, User
from app.models.enums import JobStatus
from app.repositories import jobs
from app.repositories.reference import Catalog, get_catalog
from app.schemas.common import Page
from app.schemas.job import JobIn, JobOut, JobSummary, JobUpdate, validate_job_fields
from app.services import mappers
from app.services.pagination import make_page

JOB_NOT_FOUND = "Job not found."


def _invalidate(job_id: int) -> None:
    cache = get_cache()
    cache.invalidate_prefix(("jobsearch",))
    cache.invalidate_prefix(("candrank", job_id))


def _skill_flags(catalog: Catalog, required: list[str], nice: list[str]) -> dict[int, bool]:
    flags = dict.fromkeys(catalog.resolve_skills(required), True)
    flags.update(dict.fromkeys(catalog.resolve_skills(nice), False))
    return flags


def get_owned(db: Session, employer: User, job_id: int) -> Job:
    """Load a job only if the employer owns it. Anyone else gets the same 404 as a missing id."""
    job = jobs.get(db, job_id)
    if job is None or job.employer_id != employer.id:
        raise NotFound(JOB_NOT_FOUND)
    return job


def _to_out(job: Job, catalog: Catalog) -> JobOut:
    return mappers.job_out(job, jobs.to_row(job), catalog)


def create(db: Session, employer: User, data: JobIn) -> JobOut:
    catalog = get_catalog(db)
    skills = _skill_flags(catalog, data.required_skills, data.nice_skills)
    if data.location_id:
        catalog.check_locations([data.location_id])
    fields = data.model_dump(exclude={"required_skills", "nice_skills"})
    job = jobs.create(db, employer.id, fields, skills)
    _invalidate(job.id)
    return _to_out(job, catalog)


def update(db: Session, employer: User, job_id: int, data: JobUpdate) -> JobOut:
    job = get_owned(db, employer, job_id)
    catalog = get_catalog(db)
    changes = data.model_dump(exclude_unset=True, exclude={"required_skills", "nice_skills"})

    current = jobs.to_row(job)
    names = catalog.skill_names
    merged = SimpleNamespace(
        required_skills=(
            data.required_skills
            if data.required_skills is not None
            else [names[i] for i in current.required]
        ),
        nice_skills=(
            data.nice_skills if data.nice_skills is not None else [names[i] for i in current.nice]
        ),
        min_exp=changes.get("min_exp", job.min_exp),
        max_exp=changes.get("max_exp", job.max_exp),
        is_remote=changes.get("is_remote", job.is_remote),
        location_id=changes.get("location_id", job.location_id),
    )
    try:
        validate_job_fields(merged)
    except ValueError as exc:
        raise Unprocessable(str(exc)) from exc
    if "location_id" in changes:
        catalog.check_locations([changes["location_id"]])

    replace_skills = data.required_skills is not None or data.nice_skills is not None
    skills = (
        _skill_flags(catalog, merged.required_skills, merged.nice_skills)
        if replace_skills
        else None
    )
    updated = jobs.update(db, job, changes, skills)
    _invalidate(job_id)
    return _to_out(updated, catalog)


def close(db: Session, employer: User, job_id: int) -> JobOut:
    job = get_owned(db, employer, job_id)
    updated = jobs.update(db, job, {"status": JobStatus.CLOSED.value}, None)
    _invalidate(job_id)
    return _to_out(updated, get_catalog(db))


def delete(db: Session, employer: User, job_id: int) -> None:
    jobs.delete_job(db, get_owned(db, employer, job_id))
    _invalidate(job_id)


def list_mine(db: Session, employer: User, page: int, page_size: int) -> Page[JobSummary]:
    rows, total = jobs.list_for_employer(db, employer.id, page, page_size)
    catalog = get_catalog(db)
    items = [mappers.job_summary(jobs.to_row(job), catalog) for job in rows]
    return make_page(items, page, page_size, total)
