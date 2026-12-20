from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session, selectinload

from app.models import CandidateLocation, CandidateProfile, CandidateSkill
from app.repositories.rows import CandidateRow


def get_by_user_id(db: Session, user_id: int) -> CandidateProfile | None:
    stmt = (
        select(CandidateProfile)
        .where(CandidateProfile.user_id == user_id)
        .options(selectinload(CandidateProfile.skills), selectinload(CandidateProfile.locations))
    )
    return db.execute(stmt).scalar_one_or_none()


def id_for_user(db: Session, user_id: int) -> int | None:
    stmt = select(CandidateProfile.id).where(CandidateProfile.user_id == user_id)
    return db.execute(stmt).scalar_one_or_none()


def shares_required_skill(db: Session, candidate_id: int, skill_ids: frozenset[int]) -> bool:
    stmt = select(CandidateSkill.skill_id).where(
        CandidateSkill.candidate_id == candidate_id, CandidateSkill.skill_id.in_(skill_ids)
    )
    return db.execute(stmt.limit(1)).first() is not None


def save(
    db: Session,
    user_id: int,
    fields: dict,
    skills: dict[int, float | None] | None,
    location_ids: list[int] | None,
) -> CandidateProfile:
    """Create the user's profile or update it. A None list leaves that list untouched."""
    profile = get_by_user_id(db, user_id)
    if profile is None:
        profile = CandidateProfile(user_id=user_id, **fields)
        db.add(profile)
        db.flush()
    else:
        for name, value in fields.items():
            setattr(profile, name, value)

    if skills is not None:
        db.execute(delete(CandidateSkill).where(CandidateSkill.candidate_id == profile.id))
        if skills:
            db.execute(
                insert(CandidateSkill),
                [
                    {"candidate_id": profile.id, "skill_id": s, "years": y}
                    for s, y in skills.items()
                ],
            )
    if location_ids is not None:
        db.execute(delete(CandidateLocation).where(CandidateLocation.candidate_id == profile.id))
        if location_ids:
            db.execute(
                insert(CandidateLocation),
                [{"candidate_id": profile.id, "location_id": loc} for loc in location_ids],
            )
    db.commit()
    db.expire_all()
    return get_by_user_id(db, user_id)  # type: ignore[return-value]


def delete_profile(db: Session, profile: CandidateProfile) -> None:
    db.delete(profile)
    db.commit()


def load_rows(db: Session, ids: list[int]) -> list[CandidateRow]:
    """Batch-load profiles, skills and locations for the ids, preserving the order given."""
    if not ids:
        return []
    profiles = {
        r.id: r
        for r in db.execute(
            select(
                CandidateProfile.id,
                CandidateProfile.full_name,
                CandidateProfile.total_experience_years,
                CandidateProfile.job_type_pref,
            ).where(CandidateProfile.id.in_(ids))
        )
    }
    skills: dict[int, dict[int, float | None]] = {i: {} for i in profiles}
    for cid, sid, years in db.execute(
        select(CandidateSkill.candidate_id, CandidateSkill.skill_id, CandidateSkill.years).where(
            CandidateSkill.candidate_id.in_(ids)
        )
    ):
        skills[cid][sid] = years
    locations: dict[int, set[int]] = {i: set() for i in profiles}
    for cid, lid in db.execute(
        select(CandidateLocation.candidate_id, CandidateLocation.location_id).where(
            CandidateLocation.candidate_id.in_(ids)
        )
    ):
        locations[cid].add(lid)
    return [
        CandidateRow(
            id=i,
            full_name=profiles[i].full_name,
            experience=profiles[i].total_experience_years,
            job_type_pref=profiles[i].job_type_pref,
            skill_years=skills[i],
            location_ids=frozenset(locations[i]),
        )
        for i in ids
        if i in profiles
    ]
