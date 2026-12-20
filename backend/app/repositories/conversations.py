from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import CandidateProfile, Conversation, Job, Message
from app.models.base import utcnow
from app.models.enums import Role

MAX_MESSAGES = 200  # a thread shows its most recent messages


def _owned_by(role: str, owner_id: int):
    """Rows the caller takes part in. owner_id is a profile id or an employer's user id."""
    if role == Role.CANDIDATE.value:
        return Conversation.candidate_id == owner_id
    return Job.employer_id == owner_id


def get_for(db: Session, conversation_id: int, role: str, owner_id: int):
    """The conversation and its header, or None if the caller is not part of it."""
    stmt = (
        select(
            Conversation.id,
            Job.id.label("job_id"),
            Job.title,
            Job.company,
            Job.status.label("job_status"),
            CandidateProfile.full_name,
        )
        .join(Job, Job.id == Conversation.job_id)
        .join(CandidateProfile, CandidateProfile.id == Conversation.candidate_id)
        .where(Conversation.id == conversation_id, _owned_by(role, owner_id))
    )
    return db.execute(stmt).first()


def list_for(db: Session, role: str, owner_id: int, page: int, page_size: int):
    """One query for the whole inbox page, whatever its size."""
    last_body = (
        select(Message.body)
        .where(Message.conversation_id == Conversation.id)
        .order_by(Message.id.desc())
        .limit(1)
        .correlate(Conversation)
        .scalar_subquery()
    )
    unread = (
        select(func.count(Message.id))
        .where(
            Message.conversation_id == Conversation.id,
            Message.sender_role != role,
            Message.read_at.is_(None),
        )
        .correlate(Conversation)
        .scalar_subquery()
    )
    base = (
        select(Conversation.id)
        .join(Job, Job.id == Conversation.job_id)
        .where(_owned_by(role, owner_id))
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    stmt = (
        base.add_columns(
            Job.id.label("job_id"),
            Job.title,
            Job.company,
            Job.status.label("job_status"),
            CandidateProfile.full_name,
            Conversation.last_message_at,
            last_body.label("last_message"),
            unread.label("unread"),
        )
        .join(CandidateProfile, CandidateProfile.id == Conversation.candidate_id)
        .order_by(Conversation.last_message_at.desc(), Conversation.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return db.execute(stmt).all(), total


def unread_total(db: Session, role: str, owner_id: int) -> int:
    stmt = (
        select(func.count(Message.id))
        .join(Conversation, Conversation.id == Message.conversation_id)
        .join(Job, Job.id == Conversation.job_id)
        .where(_owned_by(role, owner_id), Message.sender_role != role, Message.read_at.is_(None))
    )
    return db.scalar(stmt) or 0


def messages(db: Session, conversation_id: int) -> list[Message]:
    stmt = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.id.desc())
        .limit(MAX_MESSAGES)
    )
    return list(db.execute(stmt).scalars())[::-1]


def find_id(db: Session, job_id: int, candidate_id: int) -> int | None:
    stmt = select(Conversation.id).where(
        Conversation.job_id == job_id, Conversation.candidate_id == candidate_id
    )
    return db.execute(stmt).scalar_one_or_none()


def start(db: Session, job_id: int, candidate_id: int) -> int:
    """Not committed here: add_message commits it, so a thread is never left empty."""
    conversation = Conversation(job_id=job_id, candidate_id=candidate_id)
    db.add(conversation)
    db.flush()
    return conversation.id


def add_message(db: Session, conversation_id: int, sender_role: str, body: str) -> Message:
    now = utcnow()
    message = Message(
        conversation_id=conversation_id, sender_role=sender_role, body=body, created_at=now
    )
    db.add(message)
    db.execute(
        update(Conversation).where(Conversation.id == conversation_id).values(last_message_at=now)
    )
    db.commit()
    return message


def mark_read(db: Session, conversation_id: int, reader_role: str) -> None:
    db.execute(
        update(Message)
        .where(
            Message.conversation_id == conversation_id,
            Message.sender_role != reader_role,
            Message.read_at.is_(None),
        )
        .values(read_at=utcnow())
    )
    db.commit()
