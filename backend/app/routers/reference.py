from typing import Annotated

from fastapi import APIRouter, Query

from app.repositories.reference import get_catalog
from app.routers.deps import AnyUser, DbSession
from app.schemas.common import CatalogSkill, LocationOut

router = APIRouter(tags=["reference"])

Search = Annotated[str, Query(max_length=60)]
MAX_SKILLS_PAGE = 2000  # above the size of the catalog, so one request returns all of it


@router.get("/skills", response_model=list[CatalogSkill])
def list_skills(
    _: AnyUser,
    db: DbSession,
    q: Search = "",
    limit: Annotated[int, Query(ge=1, le=MAX_SKILLS_PAGE)] = MAX_SKILLS_PAGE,
) -> list[CatalogSkill]:
    """The full skill list (served from an in-memory cache), optionally filtered by name."""
    return get_catalog(db).search_skills(q, limit)


@router.get("/locations", response_model=list[LocationOut])
def list_locations(
    _: AnyUser, db: DbSession, q: Search = "", limit: Annotated[int, Query(ge=1, le=100)] = 20
) -> list[LocationOut]:
    return get_catalog(db).search_locations(q, limit)
