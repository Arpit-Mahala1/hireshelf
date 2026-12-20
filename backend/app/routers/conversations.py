from typing import Annotated

from fastapi import APIRouter, Depends, Path, status

from app.routers.deps import AnyUser, DbSession, Paging, limit_messages
from app.schemas.common import MAX_ID, ErrorOut, Page
from app.schemas.conversation import (
    ConversationDetail,
    ConversationSummary,
    MessageIn,
    SentOut,
    UnreadOut,
)
from app.services import conversations as service

router = APIRouter(prefix="/conversations", tags=["messages"])
NOT_FOUND = {404: {"model": ErrorOut}}
ConversationId = Annotated[int, Path(ge=1, le=MAX_ID)]


@router.get("", response_model=Page[ConversationSummary])
def inbox(user: AnyUser, db: DbSession, paging: Paging) -> Page[ConversationSummary]:
    return service.list_mine(db, user, paging.page, paging.page_size)


@router.get("/unread-count", response_model=UnreadOut)
def unread_count(user: AnyUser, db: DbSession) -> UnreadOut:
    return UnreadOut(unread=service.unread_count(db, user))


@router.get("/{conversation_id}", response_model=ConversationDetail, responses=NOT_FOUND)
def read_thread(conversation_id: ConversationId, user: AnyUser, db: DbSession):
    return service.get(db, user, conversation_id)


@router.post(
    "/{conversation_id}/messages",
    response_model=SentOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_messages)],
    responses=NOT_FOUND,
)
def reply(conversation_id: ConversationId, data: MessageIn, user: AnyUser, db: DbSession):
    return service.reply(db, user, conversation_id, data.body)


@router.post("/{conversation_id}/read", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND)
def mark_read(conversation_id: ConversationId, user: AnyUser, db: DbSession) -> None:
    service.mark_read(db, user, conversation_id)
