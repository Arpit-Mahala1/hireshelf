"""Skills and locations. Both tables are small and rarely change, so they are held in memory."""

import re
from dataclasses import dataclass

from sqlalchemy import Connection, insert, select
from sqlalchemy.orm import Session

from app.core.cache import get_cache
from app.core.config import get_settings
from app.core.errors import Unprocessable
from app.data.skills import CATEGORY_OF, SKILLS
from app.models import Location, Skill
from app.schemas.common import CatalogSkill, LocationOut


def slugify(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip()).lower()


def add_missing_skills(conn: Connection) -> int:
    """Inserts catalog skills the database does not have yet. Never changes existing rows."""
    known = set(conn.scalars(select(Skill.slug)))
    missing = [{"name": s, "slug": slugify(s)} for s in SKILLS if slugify(s) not in known]
    if missing:
        conn.execute(insert(Skill), missing)
    return len(missing)


@dataclass(frozen=True)
class Catalog:
    skills: tuple[CatalogSkill, ...]  # sorted by name
    skill_names: dict[int, str]
    skill_ids: dict[str, int]  # slug -> id
    locations: tuple[LocationOut, ...]  # sorted by label
    location_by_id: dict[int, LocationOut]

    def resolve_skills(self, names: list[str]) -> list[int]:
        ids, unknown = [], []
        for name in names:
            skill_id = self.skill_ids.get(slugify(name))
            (ids if skill_id else unknown).append(skill_id or name)
        if unknown:
            raise Unprocessable(
                "Some skills are not in the skill list.",
                fields=[{"field": "skills", "message": f"Unknown skill: {n}"} for n in unknown],
            )
        return ids

    def check_locations(self, location_ids: list[int]) -> None:
        unknown = [i for i in location_ids if i not in self.location_by_id]
        if unknown:
            raise Unprocessable(
                "Some locations do not exist.",
                fields=[
                    {"field": "location_ids", "message": f"Unknown location: {i}"} for i in unknown
                ],
            )

    def search_locations(self, query: str, limit: int) -> list[LocationOut]:
        needle = query.strip().lower()
        matches = (loc for loc in self.locations if needle in loc.label.lower())
        return [loc for _, loc in zip(range(limit), matches, strict=False)]

    def search_skills(self, query: str, limit: int) -> list[CatalogSkill]:
        needle = slugify(query)
        matches = (s for s in self.skills if needle in s.name.lower())
        return [s for _, s in zip(range(limit), matches, strict=False)]


def _load_catalog(db: Session) -> Catalog:
    skills = db.execute(select(Skill.id, Skill.name, Skill.slug).order_by(Skill.name)).all()
    places = db.execute(select(Location).order_by(Location.city, Location.region)).scalars().all()
    locations = tuple(LocationOut(id=p.id, label=p.label, country=p.country) for p in places)
    return Catalog(
        skills=tuple(
            CatalogSkill(id=s.id, name=s.name, category=CATEGORY_OF.get(s.name, "Other"))
            for s in skills
        ),
        skill_names={s.id: s.name for s in skills},
        skill_ids={s.slug: s.id for s in skills},
        locations=locations,
        location_by_id={loc.id: loc for loc in locations},
    )


def get_catalog(db: Session) -> Catalog:
    ttl = get_settings().skills_cache_ttl_seconds
    return get_cache().get_or_compute(("catalog",), ttl, lambda: _load_catalog(db))
