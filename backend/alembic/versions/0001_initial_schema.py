"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-12-18 22:23:36.136972
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "locations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("city", sa.String(length=80), nullable=False),
        sa.Column("region", sa.String(length=80), nullable=False),
        sa.Column("country", sa.String(length=80), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("city", "region", "country", name="uq_locations_place"),
    )
    op.create_table(
        "revoked_tokens",
        sa.Column("jti", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("jti"),
    )
    with op.batch_alter_table("revoked_tokens", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_revoked_tokens_expires_at"), ["expires_at"], unique=False
        )

    op.create_table(
        "skills",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("slug", sa.String(length=60), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("role IN ('candidate', 'employer')", name="ck_users_role"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
    )
    op.create_table(
        "candidate_profiles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("full_name", sa.String(length=100), nullable=False),
        sa.Column("total_experience_years", sa.Float(), nullable=False),
        sa.Column("job_type_pref", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "job_type_pref IN ('job', 'internship', 'either')", name="ck_candidate_pref"
        ),
        sa.CheckConstraint("total_experience_years >= 0", name="ck_candidate_exp"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_table(
        "jobs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("employer_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("company", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("location_id", sa.Integer(), nullable=True),
        sa.Column("job_type", sa.String(length=16), nullable=False),
        sa.Column("is_remote", sa.Boolean(), nullable=False),
        sa.Column("min_exp", sa.Integer(), nullable=False),
        sa.Column("max_exp", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("required_count", sa.Integer(), nullable=False),
        sa.Column("nice_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("job_type IN ('job', 'internship')", name="ck_jobs_type"),
        sa.CheckConstraint("status IN ('open', 'closed')", name="ck_jobs_status"),
        sa.CheckConstraint("min_exp >= 0 AND max_exp >= min_exp", name="ck_jobs_exp_range"),
        sa.ForeignKeyConstraint(["employer_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["location_id"],
            ["locations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("jobs", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_jobs_employer_id"), ["employer_id"], unique=False)
        batch_op.create_index(
            "ix_jobs_status_type_location", ["status", "job_type", "location_id"], unique=False
        )

    op.create_table(
        "candidate_locations",
        sa.Column("candidate_id", sa.Integer(), nullable=False),
        sa.Column("location_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["candidate_id"], ["candidate_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["location_id"],
            ["locations.id"],
        ),
        sa.PrimaryKeyConstraint("candidate_id", "location_id"),
    )
    with op.batch_alter_table("candidate_locations", schema=None) as batch_op:
        batch_op.create_index(
            "ix_candidate_locations_location_candidate",
            ["location_id", "candidate_id"],
            unique=False,
        )

    op.create_table(
        "candidate_skills",
        sa.Column("candidate_id", sa.Integer(), nullable=False),
        sa.Column("skill_id", sa.Integer(), nullable=False),
        sa.Column("years", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(["candidate_id"], ["candidate_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["skill_id"],
            ["skills.id"],
        ),
        sa.PrimaryKeyConstraint("candidate_id", "skill_id"),
    )
    with op.batch_alter_table("candidate_skills", schema=None) as batch_op:
        batch_op.create_index(
            "ix_candidate_skills_skill_candidate", ["skill_id", "candidate_id"], unique=False
        )

    op.create_table(
        "job_skills",
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("skill_id", sa.Integer(), nullable=False),
        sa.Column("is_required", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["skill_id"],
            ["skills.id"],
        ),
        sa.PrimaryKeyConstraint("job_id", "skill_id"),
    )
    with op.batch_alter_table("job_skills", schema=None) as batch_op:
        batch_op.create_index(
            "ix_job_skills_skill_job_required", ["skill_id", "job_id", "is_required"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("job_skills", schema=None) as batch_op:
        batch_op.drop_index("ix_job_skills_skill_job_required")

    op.drop_table("job_skills")
    with op.batch_alter_table("candidate_skills", schema=None) as batch_op:
        batch_op.drop_index("ix_candidate_skills_skill_candidate")

    op.drop_table("candidate_skills")
    with op.batch_alter_table("candidate_locations", schema=None) as batch_op:
        batch_op.drop_index("ix_candidate_locations_location_candidate")

    op.drop_table("candidate_locations")
    with op.batch_alter_table("jobs", schema=None) as batch_op:
        batch_op.drop_index("ix_jobs_status_type_location")
        batch_op.drop_index(batch_op.f("ix_jobs_employer_id"))

    op.drop_table("jobs")
    op.drop_table("candidate_profiles")
    op.drop_table("users")
    op.drop_table("skills")
    with op.batch_alter_table("revoked_tokens", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_revoked_tokens_expires_at"))

    op.drop_table("revoked_tokens")
    op.drop_table("locations")
