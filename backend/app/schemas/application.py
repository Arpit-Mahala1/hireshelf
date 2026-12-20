from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, StringConstraints

from app.models.enums import ApplicationStatus, JobStatus
from app.schemas.common import StrictModel, no_control_chars
from app.schemas.match import CandidateCard, MatchOut

CoverNote = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=2000),
    AfterValidator(no_control_chars),
]


class ApplyIn(StrictModel):
    cover_note: CoverNote = ""


class ApplicationDecision(StrictModel):
    """What an employer may set. "applied" and "withdrawn" belong to the candidate."""

    status: Literal["shortlisted", "rejected"]


class JobRef(BaseModel):
    id: int
    title: str
    company: str
    status: JobStatus


class ApplicationOut(BaseModel):
    id: int
    job: JobRef
    status: ApplicationStatus
    cover_note: str
    created_at: datetime
    conversation_id: int | None = None


class ApplicantOut(BaseModel):
    """One application as the employer sees it. No email address."""

    id: int
    status: ApplicationStatus
    cover_note: str
    created_at: datetime
    conversation_id: int | None = None
    candidate: CandidateCard
    match: MatchOut
