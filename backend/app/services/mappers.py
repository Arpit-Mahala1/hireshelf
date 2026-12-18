"""Convert repository rows and ORM objects into API response models."""

from app.models import CandidateProfile, Job
from app.repositories.reference import Catalog
from app.repositories.rows import CandidateRow, JobRow
from app.schemas.candidate import CandidateOut
from app.schemas.common import SkillRef, SkillYearsOut
from app.schemas.job import JobOut, JobSummary
from app.schemas.match import CandidateCard, ComponentOut, MatchOut
from app.services.matching import explain
from app.services.matching.scoring import CandidateProfileView, JobProfile, MatchResult


def job_profile(row: JobRow) -> JobProfile:
    return JobProfile(
        required=row.required,
        nice=row.nice,
        min_exp=row.min_exp,
        max_exp=row.max_exp,
        location_id=row.location_id,
        is_remote=row.is_remote,
        job_type=row.job_type,
    )


def candidate_view_from_row(row: CandidateRow) -> CandidateProfileView:
    return CandidateProfileView(
        skills=row.skills,
        experience=row.experience,
        location_ids=row.location_ids,
        job_type_pref=row.job_type_pref,
    )


def candidate_view_from_profile(profile: CandidateProfile) -> CandidateProfileView:
    return CandidateProfileView(
        skills=frozenset(s.skill_id for s in profile.skills),
        experience=profile.total_experience_years,
        location_ids=frozenset(loc.location_id for loc in profile.locations),
        job_type_pref=profile.job_type_pref,
    )


def _skill_refs(ids: frozenset[int], catalog: Catalog) -> list[SkillRef]:
    refs = [SkillRef(id=i, name=catalog.skill_names[i]) for i in ids if i in catalog.skill_names]
    return sorted(refs, key=lambda ref: ref.name.lower())


def job_summary(row: JobRow, catalog: Catalog) -> JobSummary:
    return JobSummary(
        id=row.id,
        title=row.title,
        company=row.company,
        location=catalog.location_by_id.get(row.location_id) if row.location_id else None,
        job_type=row.job_type,
        is_remote=row.is_remote,
        min_exp=row.min_exp,
        max_exp=row.max_exp,
        status=row.status,
        required_skills=_skill_refs(row.required, catalog),
        nice_skills=_skill_refs(row.nice, catalog),
        created_at=row.created_at,
    )


def job_out(job: Job, row: JobRow, catalog: Catalog) -> JobOut:
    return JobOut(
        **job_summary(row, catalog).model_dump(),
        description=job.description,
        updated_at=job.updated_at,
    )


def candidate_out(profile: CandidateProfile, catalog: Catalog) -> CandidateOut:
    skills = [
        SkillYearsOut(id=s.skill_id, name=catalog.skill_names[s.skill_id], years=s.years)
        for s in profile.skills
    ]
    locations = [catalog.location_by_id[loc.location_id] for loc in profile.locations]
    return CandidateOut(
        id=profile.id,
        full_name=profile.full_name,
        total_experience_years=profile.total_experience_years,
        job_type_pref=profile.job_type_pref,
        skills=sorted(skills, key=lambda s: s.name.lower()),
        locations=sorted(locations, key=lambda loc: loc.label),
        created_at=profile.created_at,
        updated_at=profile.updated_at,
    )


def candidate_card(row: CandidateRow, catalog: Catalog) -> CandidateCard:
    skills = [
        SkillYearsOut(id=sid, name=catalog.skill_names[sid], years=years)
        for sid, years in row.skill_years.items()
    ]
    locations = [catalog.location_by_id[i] for i in row.location_ids if i in catalog.location_by_id]
    return CandidateCard(
        id=row.id,
        full_name=row.full_name,
        total_experience_years=row.experience,
        job_type_pref=row.job_type_pref,
        skills=sorted(skills, key=lambda s: s.name.lower()),
        locations=sorted(locations, key=lambda loc: loc.label),
    )


def match_out(
    result: MatchResult, job: JobProfile, candidate: CandidateProfileView, catalog: Catalog
) -> MatchOut:
    def names(ids: frozenset[int]) -> list[str]:
        return sorted(
            (catalog.skill_names[i] for i in ids if i in catalog.skill_names), key=str.lower
        )

    return MatchOut(
        score=result.score,
        summary=explain.summary_line(result, job),
        reasons=explain.build_reasons(result, job, candidate, catalog.skill_names),
        components=[ComponentOut(**row) for row in explain.breakdown_rows(result)],
        matched_required=names(result.matched_required),
        missing_required=names(result.missing_required),
        matched_nice=names(result.matched_nice),
        extra_skills=names(result.extra_skills),
    )
