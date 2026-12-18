from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, model_validator

from app.models.enums import JobStatus, JobType
from app.schemas.common import EntityId, LocationOut, SkillName, SkillRef, StrictModel, text

MAX_JOB_SKILLS = 30
MAX_EXPERIENCE = 60
Experience = Annotated[int, Field(ge=0, le=MAX_EXPERIENCE)]


def validate_job_fields(job) -> None:
    required = [name.lower() for name in job.required_skills]
    nice = [name.lower() for name in job.nice_skills]
    if len(required) != len(set(required)) or len(nice) != len(set(nice)):
        raise ValueError("skills must not repeat")
    if set(required) & set(nice):
        raise ValueError("a skill cannot be both required and nice to have")
    if job.max_exp < job.min_exp:
        raise ValueError("max_exp must be at least min_exp")
    if not job.is_remote and job.location_id is None:
        raise ValueError("location_id is required unless the job is remote")


class JobIn(StrictModel):
    title: text(3, 120)
    company: text(2, 120)
    description: text(20, 8000)
    required_skills: list[SkillName] = Field(min_length=1, max_length=MAX_JOB_SKILLS)
    nice_skills: list[SkillName] = Field(default_factory=list, max_length=MAX_JOB_SKILLS)
    min_exp: Experience
    max_exp: Experience
    location_id: EntityId | None = None
    job_type: JobType
    is_remote: bool = False

    @model_validator(mode="after")
    def check_fields(self) -> "JobIn":
        validate_job_fields(self)
        return self


class JobUpdate(StrictModel):
    """Partial update. Whatever is sent is merged into the stored job and re-validated."""

    title: text(3, 120) | None = None
    company: text(2, 120) | None = None
    description: text(20, 8000) | None = None
    required_skills: list[SkillName] | None = Field(
        default=None, min_length=1, max_length=MAX_JOB_SKILLS
    )
    nice_skills: list[SkillName] | None = Field(default=None, max_length=MAX_JOB_SKILLS)
    min_exp: Experience | None = None
    max_exp: Experience | None = None
    location_id: EntityId | None = None
    job_type: JobType | None = None
    is_remote: bool | None = None


class JobSummary(BaseModel):
    id: int
    title: str
    company: str
    location: LocationOut | None
    job_type: JobType
    is_remote: bool
    min_exp: int
    max_exp: int
    status: JobStatus
    required_skills: list[SkillRef]
    nice_skills: list[SkillRef]
    created_at: datetime


class JobOut(JobSummary):
    description: str
    updated_at: datetime
