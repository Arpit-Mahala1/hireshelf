from dataclasses import dataclass

from sqlalchemy import Float, case, cast, delete, func, insert, select
from sqlalchemy.orm import Session, selectinload

from app.models import Job, JobSkill
from app.models.enums import JobStatus
from app.repositories.rows import JobRow


@dataclass(frozen=True)
class JobFilters:
    job_type: str | None = None
    location_id: int | None = None
    remote_only: bool = False
    experience: float | None = None  # keep jobs whose min-max range contains this many years


def _skill_rows(skill_ids: dict[int, bool]) -> list[dict]:
    return [{"skill_id": sid, "is_required": req} for sid, req in skill_ids.items()]


def create(db: Session, employer_id: int, fields: dict, skills: dict[int, bool]) -> Job:
    job = Job(
        employer_id=employer_id,
        required_count=sum(skills.values()),
        nice_count=len(skills) - sum(skills.values()),
        **fields,
    )
    db.add(job)
    db.flush()
    db.execute(insert(JobSkill), [{"job_id": job.id, **r} for r in _skill_rows(skills)])
    db.commit()
    return get(db, job.id)  # type: ignore[return-value]


def get(db: Session, job_id: int) -> Job | None:
    stmt = select(Job).where(Job.id == job_id).options(selectinload(Job.skills))
    return db.execute(stmt).scalar_one_or_none()


def list_for_employer(
    db: Session, employer_id: int, page: int, page_size: int
) -> tuple[list[Job], int]:
    base = select(Job).where(Job.employer_id == employer_id)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    stmt = (
        base.order_by(Job.created_at.desc(), Job.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .options(selectinload(Job.skills))
    )
    return list(db.execute(stmt).scalars()), total


def update(db: Session, job: Job, fields: dict, skills: dict[int, bool] | None) -> Job:
    for name, value in fields.items():
        setattr(job, name, value)
    if skills is not None:
        db.execute(delete(JobSkill).where(JobSkill.job_id == job.id))
        db.execute(insert(JobSkill), [{"job_id": job.id, **r} for r in _skill_rows(skills)])
        job.required_count = sum(skills.values())
        job.nice_count = len(skills) - sum(skills.values())
    db.commit()
    db.expire_all()
    return get(db, job.id)  # type: ignore[return-value]


def delete_job(db: Session, job: Job) -> None:
    db.delete(job)
    db.commit()


def to_row(job: Job) -> JobRow:
    return JobRow(
        id=job.id,
        title=job.title,
        company=job.company,
        location_id=job.location_id,
        job_type=job.job_type,
        is_remote=job.is_remote,
        min_exp=job.min_exp,
        max_exp=job.max_exp,
        status=job.status,
        created_at=job.created_at,
        required=frozenset(s.skill_id for s in job.skills if s.is_required),
        nice=frozenset(s.skill_id for s in job.skills if not s.is_required),
    )


def shortlist_for_candidate(
    db: Session, skill_ids: list[int], filters: JobFilters, limit: int
) -> list[JobRow]:
    """Open jobs sharing at least one required skill, best required-coverage first.

    Starts from the (skill_id, job_id, is_required) index entries for the candidate's skills,
    so only jobs that can possibly match are touched.
    """
    required = func.sum(case((JobSkill.is_required.is_(True), 1), else_=0))
    nice = func.sum(case((JobSkill.is_required.is_(True), 0), else_=1))
    coverage = cast(required, Float) / func.max(Job.required_count)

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
        .having(required >= 1)
        .order_by(coverage.desc(), nice.desc(), Job.id.asc())
        .limit(limit)
    )
    return load_rows(db, list(db.execute(stmt).scalars()))


def load_rows(db: Session, ids: list[int]) -> list[JobRow]:
    """Batch-load jobs and their skill sets for the ids, preserving the order given."""
    if not ids:
        return []
    jobs = {
        r.id: r
        for r in db.execute(
            select(
                Job.id,
                Job.title,
                Job.company,
                Job.location_id,
                Job.job_type,
                Job.is_remote,
                Job.min_exp,
                Job.max_exp,
                Job.status,
                Job.created_at,
            ).where(Job.id.in_(ids))
        )
    }
    required: dict[int, set[int]] = {i: set() for i in jobs}
    nice: dict[int, set[int]] = {i: set() for i in jobs}
    for job_id, skill_id, is_required in db.execute(
        select(JobSkill.job_id, JobSkill.skill_id, JobSkill.is_required).where(
            JobSkill.job_id.in_(ids)
        )
    ):
        (required if is_required else nice)[job_id].add(skill_id)
    return [
        JobRow(**jobs[i]._asdict(), required=frozenset(required[i]), nice=frozenset(nice[i]))
        for i in ids
        if i in jobs
    ]
