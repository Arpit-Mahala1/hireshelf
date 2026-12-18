from enum import StrEnum


class Role(StrEnum):
    CANDIDATE = "candidate"
    EMPLOYER = "employer"


class JobType(StrEnum):
    JOB = "job"
    INTERNSHIP = "internship"


class JobTypePreference(StrEnum):
    JOB = "job"
    INTERNSHIP = "internship"
    EITHER = "either"


class JobStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"


def check_in(column: str, enum_cls: type[StrEnum]) -> str:
    """SQL text for a CHECK constraint restricting a column to an enum's values."""
    values = ", ".join(f"'{member.value}'" for member in enum_cls)
    return f"{column} IN ({values})"
