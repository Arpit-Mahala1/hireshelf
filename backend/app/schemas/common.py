"""Shared field types and validators. Every string input has a length limit and a character rule."""

import re
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
SKILL_NAME_PATTERN = r"^[A-Za-z0-9.][A-Za-z0-9 .+#/&()\-]{0,59}$"
MAX_ID = 2**31 - 1


def _no_control_chars(value: str) -> str:
    if CONTROL_CHARS.search(value):
        raise ValueError("must not contain control characters")
    return value


def _person_name(value: str) -> str:
    allowed = " .'-"
    if not value[0].isalpha() or not all(ch.isalpha() or ch in allowed for ch in value):
        raise ValueError("may only contain letters, spaces, apostrophes, periods and hyphens")
    return value


def text(min_length: int, max_length: int):
    return Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length),
        AfterValidator(_no_control_chars),
    ]


PersonName = Annotated[text(2, 100), AfterValidator(_person_name)]
SkillName = Annotated[str, StringConstraints(strip_whitespace=True, pattern=SKILL_NAME_PATTERN)]
EntityId = Annotated[int, Field(ge=1, le=MAX_ID)]
Years = Annotated[float, Field(ge=0, le=60)]


class StrictModel(BaseModel):
    """Input models reject unknown fields, which blocks mass-assignment style attacks."""

    model_config = ConfigDict(extra="forbid")


class Page[T](BaseModel):
    items: list[T]
    page: int
    page_size: int
    total: int
    total_pages: int
    # True when more rows matched than the scoring shortlist holds; see docs/MATCHING.md.
    truncated: bool = False


class ErrorBody(BaseModel):
    code: str
    message: str
    fields: list[dict[str, str]] | None = None


class ErrorOut(BaseModel):
    error: ErrorBody


class SkillRef(BaseModel):
    id: int
    name: str


class CatalogSkill(SkillRef):
    category: str


class SkillYearsOut(SkillRef):
    years: float | None = None


class LocationOut(BaseModel):
    id: int
    label: str
    country: str
