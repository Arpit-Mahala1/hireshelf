from sqlalchemy import delete, func, insert, select
from sqlalchemy.orm import Session, selectinload

from app.models import Job, JobSkill
from app.repositories.rows import JobRow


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
