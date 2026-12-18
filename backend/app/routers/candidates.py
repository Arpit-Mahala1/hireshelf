from fastapi import APIRouter, status

from app.routers.deps import CandidateUser, DbSession
from app.schemas.candidate import CandidateIn, CandidateOut, CandidateUpdate
from app.schemas.common import ErrorOut
from app.services import candidates as service

router = APIRouter(prefix="/candidates", tags=["candidate profile"])
NOT_FOUND = {404: {"model": ErrorOut}}


@router.get("/me", response_model=CandidateOut, responses=NOT_FOUND)
def get_my_profile(user: CandidateUser, db: DbSession) -> CandidateOut:
    return service.get_profile(db, user)


@router.put("/me", response_model=CandidateOut)
def save_my_profile(data: CandidateIn, user: CandidateUser, db: DbSession) -> CandidateOut:
    """Create the profile, or replace it if one exists."""
    return service.save_profile(db, user, data)


@router.patch("/me", response_model=CandidateOut, responses=NOT_FOUND)
def update_my_profile(data: CandidateUpdate, user: CandidateUser, db: DbSession) -> CandidateOut:
    return service.update_profile(db, user, data)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND)
def delete_my_profile(user: CandidateUser, db: DbSession) -> None:
    service.delete_profile(db, user)
