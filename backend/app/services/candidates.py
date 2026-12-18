from sqlalchemy.orm import Session

from app.core.cache import get_cache
from app.core.errors import NotFound
from app.models import CandidateProfile, User
from app.repositories import candidates
from app.repositories.reference import get_catalog
from app.schemas.candidate import CandidateIn, CandidateOut, CandidateUpdate, SkillEntry
from app.services import mappers

NO_PROFILE = "You have not created a profile yet."


def _invalidate(user_id: int) -> None:
    """Drop cached rankings that were computed from this candidate's old data."""
    cache = get_cache()
    cache.invalidate_prefix(("jobsearch", user_id))
    cache.invalidate_prefix(("candrank",))


def _skill_map(entries: list[SkillEntry], db: Session) -> dict[int, float | None]:
    catalog = get_catalog(db)
    ids = catalog.resolve_skills([e.name for e in entries])
    return {sid: entry.years for sid, entry in zip(ids, entries, strict=True)}


def _check_locations(db: Session, location_ids: list[int]) -> None:
    get_catalog(db).check_locations(location_ids)


def require_profile(db: Session, user: User) -> CandidateProfile:
    profile = candidates.get_by_user_id(db, user.id)
    if profile is None:
        raise NotFound(NO_PROFILE, code="profile_required")
    return profile


def get_profile(db: Session, user: User) -> CandidateOut:
    return mappers.candidate_out(require_profile(db, user), get_catalog(db))


def save_profile(db: Session, user: User, data: CandidateIn) -> CandidateOut:
    skills = _skill_map(data.skills, db)
    _check_locations(db, data.location_ids)
    fields = data.model_dump(include={"full_name", "total_experience_years", "job_type_pref"})
    profile = candidates.save(db, user.id, fields, skills, data.location_ids)
    _invalidate(user.id)
    return mappers.candidate_out(profile, get_catalog(db))


def update_profile(db: Session, user: User, data: CandidateUpdate) -> CandidateOut:
    require_profile(db, user)
    changes = data.model_dump(exclude_unset=True, exclude={"skills", "location_ids"})
    skills = _skill_map(data.skills, db) if data.skills is not None else None
    if data.location_ids is not None:
        _check_locations(db, data.location_ids)
    profile = candidates.save(db, user.id, changes, skills, data.location_ids)
    _invalidate(user.id)
    return mappers.candidate_out(profile, get_catalog(db))


def delete_profile(db: Session, user: User) -> None:
    candidates.delete_profile(db, require_profile(db, user))
    _invalidate(user.id)
