from datetime import datetime

from sqlalchemy import CheckConstraint, Float, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, UTCDateTime, utcnow
from app.models.enums import JobTypePreference, check_in


class CandidateProfile(Base):
    __tablename__ = "candidate_profiles"
    __table_args__ = (
        CheckConstraint(check_in("job_type_pref", JobTypePreference), name="ck_candidate_pref"),
        CheckConstraint("total_experience_years >= 0", name="ck_candidate_exp"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    full_name: Mapped[str] = mapped_column(String(100))
    total_experience_years: Mapped[float] = mapped_column(Float)
    job_type_pref: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)

    skills: Mapped[list["CandidateSkill"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )
    locations: Mapped[list["CandidateLocation"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )


class CandidateSkill(Base):
    """Candidate-to-skill link. The (skill_id, candidate_id) index is the inverted index."""

    __tablename__ = "candidate_skills"
    __table_args__ = (Index("ix_candidate_skills_skill_candidate", "skill_id", "candidate_id"),)

    candidate_id: Mapped[int] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id"), primary_key=True)
    years: Mapped[float | None] = mapped_column(Float)


class CandidateLocation(Base):
    __tablename__ = "candidate_locations"
    __table_args__ = (
        Index("ix_candidate_locations_location_candidate", "location_id", "candidate_id"),
    )

    candidate_id: Mapped[int] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"), primary_key=True)
