from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.models import Application, Conversation, Job
from app.models.base import utcnow
from app.models.enums import ApplicationStatus

_conversation_id = (
    select(Conversation.id)
    .where(
        and_(
            Conversation.job_id == Application.job_id,
            Conversation.candidate_id == Application.candidate_id,
        )
    )
    .correlate(Application)
    .scalar_subquery()
)
_own_columns = (
    Application.id,
    Application.status,
    Application.cover_note,
    Application.created_at,
    _conversation_id.label("conversation_id"),
)
_job_columns = (
    Job.id.label("job_id"),
    Job.title,
    Job.company,
    Job.status.label("job_status"),
)


def get(db: Session, application_id: int) -> Application | None:
    return db.get(Application, application_id)


def find(db: Session, job_id: int, candidate_id: int) -> Application | None:
    stmt = select(Application).where(
        Application.job_id == job_id, Application.candidate_id == candidate_id
    )
    return db.execute(stmt).scalar_one_or_none()


def state_for(db: Session, job_id: int, candidate_id: int) -> dict | None:
    stmt = select(*_own_columns).where(
        Application.job_id == job_id, Application.candidate_id == candidate_id
    )
    row = db.execute(stmt).first()
    return row._asdict() if row else None


def with_job(db: Session, application_id: int):
    stmt = (
        select(*_own_columns, *_job_columns)
        .join(Job, Job.id == Application.job_id)
        .where(Application.id == application_id)
    )
    return db.execute(stmt).one()


def list_for_candidate(db: Session, candidate_id: int, page: int, page_size: int):
    where = Application.candidate_id == candidate_id
    total = db.scalar(select(func.count(Application.id)).where(where)) or 0
    stmt = (
        select(*_own_columns, *_job_columns)
        .join(Job, Job.id == Application.job_id)
        .where(where)
        .order_by(Application.created_at.desc(), Application.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return db.execute(stmt).all(), total


def live_for_job(db: Session, job_id: int, limit: int):
    """Newest applications to a job, leaving out the withdrawn ones."""
    stmt = (
        select(Application.candidate_id, *_own_columns)
        .where(
            Application.job_id == job_id,
            Application.status != ApplicationStatus.WITHDRAWN.value,
        )
        .order_by(Application.created_at.desc(), Application.id.desc())
        .limit(limit)
    )
    return db.execute(stmt).all()


def create(db: Session, job_id: int, candidate_id: int, cover_note: str) -> Application:
    application = Application(job_id=job_id, candidate_id=candidate_id, cover_note=cover_note)
    db.add(application)
    db.commit()
    return application


def set_status(db: Session, application: Application, status: ApplicationStatus) -> None:
    application.status = status.value
    db.commit()


def reopen(db: Session, application: Application, cover_note: str) -> None:
    """A withdrawn application sent again counts as new."""
    application.status = ApplicationStatus.APPLIED.value
    application.cover_note = cover_note
    application.created_at = utcnow()
    db.commit()
