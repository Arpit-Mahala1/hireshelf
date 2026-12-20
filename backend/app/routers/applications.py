from typing import Annotated

from fastapi import APIRouter, Path

from app.routers.deps import CandidateUser, DbSession, EmployerUser, Paging
from app.schemas.application import ApplicationDecision, ApplicationOut
from app.schemas.common import MAX_ID, ErrorOut, Page
from app.services import applications as service

router = APIRouter(prefix="/applications", tags=["applications"])
ERRORS = {404: {"model": ErrorOut}, 409: {"model": ErrorOut}}
ApplicationId = Annotated[int, Path(ge=1, le=MAX_ID)]


@router.get("/mine", response_model=Page[ApplicationOut])
def my_applications(user: CandidateUser, db: DbSession, paging: Paging) -> Page[ApplicationOut]:
    return service.list_mine(db, user, paging.page, paging.page_size)


@router.post("/{application_id}/withdraw", response_model=ApplicationOut, responses=ERRORS)
def withdraw(application_id: ApplicationId, user: CandidateUser, db: DbSession) -> ApplicationOut:
    return service.withdraw(db, user, application_id)


@router.patch("/{application_id}", response_model=ApplicationOut, responses=ERRORS)
def decide(
    application_id: ApplicationId,
    data: ApplicationDecision,
    user: EmployerUser,
    db: DbSession,
) -> ApplicationOut:
    """Shortlist or reject an application to one of the employer's own jobs."""
    return service.decide(db, user, application_id, data.status)
