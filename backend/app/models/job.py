from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, UTCDateTime, utcnow
from app.models.enums import JobStatus, JobType, check_in


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint(check_in("job_type", JobType), name="ck_jobs_type"),
        CheckConstraint(check_in("status", JobStatus), name="ck_jobs_status"),
        CheckConstraint("min_exp >= 0 AND max_exp >= min_exp", name="ck_jobs_exp_range"),
        Index("ix_jobs_status_type_location", "status", "job_type", "location_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    employer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    company: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    location_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"))
    job_type: Mapped[str] = mapped_column(String(16))
    is_remote: Mapped[bool] = mapped_column(Boolean, default=False)
    min_exp: Mapped[int] = mapped_column(Integer)
    max_exp: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default=JobStatus.OPEN.value)
    # Denormalised counts, kept in step by the repository. They let the shortlist query rank
    # jobs by required-skill coverage without a second aggregate over job_skills.
    required_count: Mapped[int] = mapped_column(Integer, default=0)
    nice_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)

    skills: Mapped[list["JobSkill"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )


class JobSkill(Base):
    """Job-to-skill link. The (skill_id, job_id, is_required) index is the inverted index."""

    __tablename__ = "job_skills"
    __table_args__ = (
        Index("ix_job_skills_skill_job_required", "skill_id", "job_id", "is_required"),
    )

    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id"), primary_key=True)
    is_required: Mapped[bool] = mapped_column(Boolean)
