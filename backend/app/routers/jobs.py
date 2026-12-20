from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status

from app.models.enums import JobType
from app.repositories.shortlists import JobFilters
from app.routers.deps import (
    AnyUser,
    CandidateUser,
    DbSession,
    EmployerUser,
    Paging,
    limit_messages,
    limit_search,
)
from app.schemas.application import ApplicantOut, ApplicationOut, ApplyIn
from app.schemas.common import MAX_ID, ErrorOut, Page, SkillName
from app.schemas.conversation import MessageIn, SentOut
from app.schemas.job import JobIn, JobOut, JobSummary, JobUpdate
from app.schemas.match import CandidateMatch, JobDetail, JobMatch
from app.services import applications as application_service
from app.services import conversations as conversation_service
from app.services import jobs as job_service
from app.services.matching import service as matching

router = APIRouter(prefix="/jobs", tags=["jobs"])
NOT_FOUND = {404: {"model": ErrorOut}}
MAX_SEARCH_SKILLS = 20
JobId = Annotated[int, Path(ge=1, le=MAX_ID)]


@router.get("/search", response_model=Page[JobMatch], dependencies=[Depends(limit_search)])
def search_jobs(
    user: CandidateUser,
    db: DbSession,
    paging: Paging,
    skills: Annotated[
        list[SkillName] | None,
        Query(max_length=MAX_SEARCH_SKILLS, description="Repeat the parameter per skill."),
    ] = None,
    job_type: JobType | None = None,
    location_id: Annotated[int | None, Query(ge=1, le=MAX_ID)] = None,
    remote: bool = False,
    experience: Annotated[
        float | None,
        Query(ge=0, le=60, description="Only jobs whose experience range includes this."),
    ] = None,
) -> Page[JobMatch]:
    """Open jobs ranked by match score for the signed-in candidate.

    Skills default to the ones on the candidate's profile.
    """
    filters = JobFilters(
        job_type=job_type.value if job_type else None,
        location_id=location_id,
        remote_only=remote,
        experience=experience,
    )
    return matching.search_jobs(db, user, skills, filters, paging.page, paging.page_size)


@router.get("/mine", response_model=Page[JobSummary])
def my_jobs(user: EmployerUser, db: DbSession, paging: Paging) -> Page[JobSummary]:
    return job_service.list_mine(db, user, paging.page, paging.page_size)


@router.post("", response_model=JobOut, status_code=status.HTTP_201_CREATED)
def create_job(data: JobIn, user: EmployerUser, db: DbSession) -> JobOut:
    return job_service.create(db, user, data)


@router.get("/{job_id}", response_model=JobDetail, responses=NOT_FOUND)
def get_job(job_id: JobId, user: AnyUser, db: DbSession) -> JobDetail:
    return matching.job_detail(db, user, job_id)


@router.patch("/{job_id}", response_model=JobOut, responses=NOT_FOUND)
def update_job(job_id: JobId, data: JobUpdate, user: EmployerUser, db: DbSession) -> JobOut:
    return job_service.update(db, user, job_id, data)


@router.post("/{job_id}/close", response_model=JobOut, responses=NOT_FOUND)
def close_job(job_id: JobId, user: EmployerUser, db: DbSession) -> JobOut:
    return job_service.close(db, user, job_id)


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND)
def delete_job(job_id: JobId, user: EmployerUser, db: DbSession) -> None:
    job_service.delete(db, user, job_id)


@router.get(
    "/{job_id}/candidates",
    response_model=Page[CandidateMatch],
    dependencies=[Depends(limit_search)],
    responses=NOT_FOUND,
)
def ranked_candidates(
    job_id: JobId, user: EmployerUser, db: DbSession, paging: Paging
) -> Page[CandidateMatch]:
    """Candidates ranked for one of the employer's own jobs."""
    return matching.candidates_for_job(db, user, job_id, paging.page, paging.page_size)


@router.post(
    "/{job_id}/applications",
    response_model=ApplicationOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_messages)],
    responses={404: {"model": ErrorOut}, 409: {"model": ErrorOut}},
)
def apply_to_job(job_id: JobId, data: ApplyIn, user: CandidateUser, db: DbSession):
    """Apply to an open job with an optional note."""
    return application_service.apply(db, user, job_id, data.cover_note)


@router.get("/{job_id}/applications", response_model=Page[ApplicantOut], responses=NOT_FOUND)
def job_applicants(job_id: JobId, user: EmployerUser, db: DbSession, paging: Paging):
    """People who applied to one of the employer's own jobs, best match first."""
    return application_service.applicants(db, user, job_id, paging.page, paging.page_size)


@router.post(
    "/{job_id}/candidates/{candidate_id}/messages",
    response_model=SentOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_messages)],
    responses=NOT_FOUND,
)
def contact_candidate(
    job_id: JobId,
    candidate_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    data: MessageIn,
    user: EmployerUser,
    db: DbSession,
):
    """Message an applicant, or a candidate who matches the job."""
    return conversation_service.contact(db, user, job_id, candidate_id, data.body)
