"""Plain dataclasses returned by the hot-path queries.

Scoring thousands of rows through ORM objects is slow, so the shortlist path reads columns
directly and works with these instead.
"""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class JobRow:
    id: int
    title: str
    company: str
    location_id: int | None
    job_type: str
    is_remote: bool
    min_exp: int
    max_exp: int
    status: str
    created_at: datetime
    required: frozenset[int]
    nice: frozenset[int]


@dataclass(frozen=True)
class CandidateRow:
    id: int
    full_name: str
    experience: float
    job_type_pref: str
    skill_years: dict[int, float | None]
    location_ids: frozenset[int]

    @property
    def skills(self) -> frozenset[int]:
        return frozenset(self.skill_years)
