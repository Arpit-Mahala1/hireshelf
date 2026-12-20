from datetime import datetime

from pydantic import BaseModel

from app.schemas.application import JobRef
from app.schemas.common import StrictModel, text


class MessageIn(StrictModel):
    body: text(1, 2000)


class MessageOut(BaseModel):
    id: int
    mine: bool
    body: str
    created_at: datetime


class SentOut(BaseModel):
    conversation_id: int
    message: MessageOut


class ConversationSummary(BaseModel):
    id: int
    job: JobRef
    counterpart: str  # the candidate's name for employers, the company for candidates
    last_message: str
    last_message_at: datetime
    unread: int


class ConversationDetail(BaseModel):
    id: int
    job: JobRef
    counterpart: str
    messages: list[MessageOut]


class UnreadOut(BaseModel):
    unread: int
