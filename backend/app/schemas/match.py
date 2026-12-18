from pydantic import BaseModel

from app.models.enums import JobTypePreference
from app.schemas.candidate import CandidateOut
from app.schemas.common import LocationOut, SkillYearsOut
from app.schemas.job import JobOut, JobSummary


class ComponentOut(BaseModel):
    key: str
    label: str
    weight: float
    fit: float
    points: float


class MatchOut(BaseModel):
    score: int
    summary: str
    reasons: list[str]
    components: list[ComponentOut]
    matched_required: list[str]
    missing_required: list[str]
    matched_nice: list[str]
    extra_skills: list[str]


class JobMatch(BaseModel):
    job: JobSummary
    match: MatchOut


class JobDetail(BaseModel):
    job: JobOut
    match: MatchOut | None = None  # only set when a candidate with a profile is looking


class CandidateCard(BaseModel):
    """What an employer sees. No email address."""

    id: int
    full_name: str
    total_experience_years: float
    job_type_pref: JobTypePreference
    skills: list[SkillYearsOut]
    locations: list[LocationOut]


class CandidateMatch(BaseModel):
    candidate: CandidateCard
    match: MatchOut


__all__ = [
    "CandidateCard",
    "CandidateMatch",
    "CandidateOut",
    "ComponentOut",
    "JobDetail",
    "JobMatch",
    "MatchOut",
]
