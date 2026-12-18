"""Turns a MatchResult into plain-English reasons. Run only for the rows on the page."""

from collections.abc import Mapping, Sequence

from app.services.matching.scoring import CandidateProfileView, JobProfile, MatchResult

COMPONENT_LABELS = {
    "required_skills": "Required skills",
    "nice_skills": "Nice-to-have skills",
    "experience": "Experience",
    "location": "Location",
    "job_type": "Job type",
}
MAX_EXTRA_SKILLS_LISTED = 5


def _names(ids: frozenset[int], skill_names: Mapping[int, str]) -> list[str]:
    return sorted((skill_names.get(i, "unknown") for i in ids), key=str.lower)


def _years(value: float) -> str:
    value = round(value, 1)
    return f"{value:g} year" + ("" if value == 1 else "s")


def _skill_reasons(
    result: MatchResult, job: JobProfile, skill_names: Mapping[int, str]
) -> list[str]:
    reasons = [
        f"Matched {len(result.matched_required)} of {len(job.required)} required skills"
        + (
            f": {', '.join(_names(result.matched_required, skill_names))}."
            if result.matched_required
            else "."
        )
    ]
    if result.missing_required:
        reasons.append(f"Missing: {', '.join(_names(result.missing_required, skill_names))}.")
    if job.nice:
        reasons.append(
            f"Matched {len(result.matched_nice)} of {len(job.nice)} nice-to-have skills."
        )
    if result.extra_skills:
        extras = _names(result.extra_skills, skill_names)
        shown = ", ".join(extras[:MAX_EXTRA_SKILLS_LISTED])
        more = len(extras) - MAX_EXTRA_SKILLS_LISTED
        reasons.append(f"Also lists {shown}" + (f" and {more} more." if more > 0 else "."))
    return reasons


def _experience_reason(job: JobProfile, candidate: CandidateProfileView) -> str:
    low, high, have = job.min_exp, job.max_exp, candidate.experience
    range_text = f"{low:g}-{high:g} years"
    if have < low:
        return f"Experience is {_years(low - have)} below the {range_text} the job asks for."
    if have > high:
        return (
            f"Experience of {_years(have)} is above the {range_text} range, "
            "so this may be over-qualified."
        )
    return f"Experience of {_years(have)} fits the {range_text} range."


def _location_reason(job: JobProfile, candidate: CandidateProfileView, fit: float) -> str:
    if job.is_remote:
        return "The job is remote."
    if fit == 1.0:
        return "The job is in one of the preferred locations."
    if not candidate.location_ids:
        return "No preferred locations set, so location is scored neutrally."
    return "The job is outside the preferred locations."


def _type_reason(job: JobProfile, candidate: CandidateProfileView, fit: float) -> str:
    if fit == 1.0:
        return f"Job type ({job.job_type}) matches the preference."
    return f"Prefers {candidate.job_type_pref}, but this is a {job.job_type} listing."


def build_reasons(
    result: MatchResult,
    job: JobProfile,
    candidate: CandidateProfileView,
    skill_names: Mapping[int, str],
) -> list[str]:
    fits = {c.key: c.fit for c in result.components}
    reasons = _skill_reasons(result, job, skill_names)
    reasons.append(_experience_reason(job, candidate))
    reasons.append(_location_reason(job, candidate, fits["location"]))
    reasons.append(_type_reason(job, candidate, fits["job_type"]))
    return reasons


def summary_line(result: MatchResult, job: JobProfile) -> str:
    required = f"{len(result.matched_required)}/{len(job.required)} required skills"
    experience_fits = next(c.fit for c in result.components if c.key == "experience") == 1.0
    experience = "experience fits" if experience_fits else "experience is outside the range"
    return f"Score {result.score}: {required}, {experience}."


def breakdown_rows(result: MatchResult) -> Sequence[dict]:
    return [
        {
            "key": c.key,
            "label": COMPONENT_LABELS[c.key],
            "weight": round(c.weight, 1),
            "fit": round(c.fit, 3),
            "points": round(c.points, 1),
        }
        for c in result.components
    ]
