from datetime import datetime

from pydantic import BaseModel, Field, model_validator

from app.models.enums import JobTypePreference
from app.schemas.common import (
    EntityId,
    LocationOut,
    PersonName,
    SkillName,
    SkillYearsOut,
    StrictModel,
    Years,
)

MAX_SKILLS = 50
MAX_LOCATIONS = 10


class SkillEntry(StrictModel):
    name: SkillName
    years: Years | None = None


def _check_unique_skills(entries: list[SkillEntry]) -> None:
    names = [entry.name.lower() for entry in entries]
    if len(names) != len(set(names)):
        raise ValueError("skills must not repeat")


class CandidateIn(StrictModel):
    """Full profile. Used by PUT, which creates the profile or replaces it."""

    full_name: PersonName
    total_experience_years: Years
    job_type_pref: JobTypePreference
    skills: list[SkillEntry] = Field(max_length=MAX_SKILLS)
    location_ids: list[EntityId] = Field(default_factory=list, max_length=MAX_LOCATIONS)

    @model_validator(mode="after")
    def check_lists(self) -> "CandidateIn":
        _check_unique_skills(self.skills)
        if len(self.location_ids) != len(set(self.location_ids)):
            raise ValueError("locations must not repeat")
        return self


class CandidateUpdate(StrictModel):
    """Partial update for PATCH. Omitted fields stay as they are."""

    full_name: PersonName | None = None
    total_experience_years: Years | None = None
    job_type_pref: JobTypePreference | None = None
    skills: list[SkillEntry] | None = Field(default=None, max_length=MAX_SKILLS)
    location_ids: list[EntityId] | None = Field(default=None, max_length=MAX_LOCATIONS)

    @model_validator(mode="after")
    def check_lists(self) -> "CandidateUpdate":
        if self.skills is not None:
            _check_unique_skills(self.skills)
        if self.location_ids is not None and len(self.location_ids) != len(set(self.location_ids)):
            raise ValueError("locations must not repeat")
        return self


class CandidateOut(BaseModel):
    id: int
    full_name: str
    total_experience_years: float
    job_type_pref: JobTypePreference
    skills: list[SkillYearsOut]
    locations: list[LocationOut]
    created_at: datetime
    updated_at: datetime
