"""In-app messages. Neither side ever sees the other's email address.

Only an employer can start a conversation, and only with someone who applied to the job or
has one of its required skills. A candidate can reply to what they have received.
"""

from sqlalchemy.orm import Session

from app.core.errors import NotFound, Unprocessable
from app.models import Message, User
from app.models.enums import ApplicationStatus, JobStatus, Role
from app.repositories import applications as application_repo
from app.repositories import candidates as candidate_repo
from app.repositories import conversations as repo
from app.repositories import jobs as job_repo
from app.schemas.application import JobRef
from app.schemas.common import Page
from app.schemas.conversation import ConversationDetail, ConversationSummary, MessageOut, SentOut
from app.services import jobs as job_service
from app.services.pagination import make_page

NOT_FOUND = "Conversation not found."
PREVIEW_LENGTH = 140


def _owner_id(db: Session, user: User) -> int:
    """What a conversation is matched against: the profile id, or the employer's user id."""
    if user.role == Role.EMPLOYER.value:
        return user.id
    return candidate_repo.id_for_user(db, user.id) or 0  # no profile: matches nothing


def _message_out(message: Message, role: str) -> MessageOut:
    return MessageOut(
        id=message.id,
        mine=message.sender_role == role,
        body=message.body,
        created_at=message.created_at,
    )


def _header(row, role: str) -> dict:
    return {
        "id": row.id,
        "job": JobRef(id=row.job_id, title=row.title, company=row.company, status=row.job_status),
        "counterpart": row.full_name if role == Role.EMPLOYER.value else row.company,
    }


def _require(db: Session, user: User, conversation_id: int):
    row = repo.get_for(db, conversation_id, user.role, _owner_id(db, user))
    if row is None:
        raise NotFound(NOT_FOUND)
    return row


def list_mine(db: Session, user: User, page: int, page_size: int) -> Page[ConversationSummary]:
    rows, total = repo.list_for(db, user.role, _owner_id(db, user), page, page_size)
    items = [
        ConversationSummary(
            **_header(row, user.role),
            last_message=(row.last_message or "")[:PREVIEW_LENGTH],
            last_message_at=row.last_message_at,
            unread=row.unread,
        )
        for row in rows
    ]
    return make_page(items, page, page_size, total)


def unread_count(db: Session, user: User) -> int:
    return repo.unread_total(db, user.role, _owner_id(db, user))


def get(db: Session, user: User, conversation_id: int) -> ConversationDetail:
    row = _require(db, user, conversation_id)
    return ConversationDetail(
        **_header(row, user.role),
        messages=[_message_out(m, user.role) for m in repo.messages(db, conversation_id)],
    )


def mark_read(db: Session, user: User, conversation_id: int) -> None:
    _require(db, user, conversation_id)
    repo.mark_read(db, conversation_id, user.role)


def reply(db: Session, user: User, conversation_id: int, body: str) -> SentOut:
    _require(db, user, conversation_id)
    message = repo.add_message(db, conversation_id, user.role, body)
    return SentOut(conversation_id=conversation_id, message=_message_out(message, user.role))


def contact(db: Session, employer: User, job_id: int, candidate_id: int, body: str) -> SentOut:
    job = job_service.get_owned(db, employer, job_id)
    conversation_id = repo.find_id(db, job_id, candidate_id)
    if conversation_id is None:
        if job.status != JobStatus.OPEN.value:
            raise Unprocessable("This job is closed, so new conversations cannot be started.")
        application = application_repo.find(db, job_id, candidate_id)
        applied = application and application.status != ApplicationStatus.WITHDRAWN.value
        required = job_repo.to_row(job).required
        # Without this check an employer could message every account by counting up ids.
        if not applied and not candidate_repo.shares_required_skill(db, candidate_id, required):
            raise NotFound("Candidate not found for this job.")
        conversation_id = repo.start(db, job_id, candidate_id)
    message = repo.add_message(db, conversation_id, employer.role, body)
    return SentOut(conversation_id=conversation_id, message=_message_out(message, employer.role))
