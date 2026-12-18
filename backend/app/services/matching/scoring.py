"""Pure scoring function: no database, no I/O, safe to call thousands of times per request.

Score = sum(weight_i * fit_i) over the components that apply, rescaled to 0-100.
The nice-to-have component does not apply when a job lists no nice-to-have skills, so its
weight is dropped and the others are rescaled. Otherwise such jobs could never reach 100.
"""

from dataclasses import dataclass, field

from app.services.matching.weights import WEIGHTS, MatchWeights


@dataclass(frozen=True)
class JobProfile:
    required: frozenset[int]
    nice: frozenset[int]
    min_exp: float
    max_exp: float
    location_id: int | None
    is_remote: bool
    job_type: str


@dataclass(frozen=True)
class CandidateProfileView:
    skills: frozenset[int]
    experience: float
    location_ids: frozenset[int]
    job_type_pref: str


@dataclass(frozen=True)
class Component:
    key: str
    weight: float  # effective weight after rescaling, so the points add up to the score
    fit: float  # 0.0 to 1.0
    points: float


@dataclass(frozen=True)
class MatchResult:
    score: int
    components: tuple[Component, ...]
    matched_required: frozenset[int]
    missing_required: frozenset[int]
    matched_nice: frozenset[int]
    extra_skills: frozenset[int] = field(default_factory=frozenset)


def experience_fit(experience: float, min_exp: float, max_exp: float, w: MatchWeights) -> float:
    if experience < min_exp:
        shortfall = min_exp - experience
        return max(0.0, 1.0 - shortfall / w.under_experience_tolerance_years)
    if experience > max_exp:
        excess = experience - max_exp
        drop = (1.0 - w.over_experience_floor) * min(
            1.0, excess / w.over_experience_tolerance_years
        )
        return 1.0 - drop
    return 1.0


def location_fit(job: JobProfile, candidate: CandidateProfileView, w: MatchWeights) -> float:
    if job.is_remote:
        return 1.0
    if not candidate.location_ids:
        return w.unknown_preference_fit
    return 1.0 if job.location_id in candidate.location_ids else 0.0


def job_type_fit(job: JobProfile, candidate: CandidateProfileView) -> float:
    return 1.0 if candidate.job_type_pref in ("either", job.job_type) else 0.0


def score_match(
    job: JobProfile,
    candidate: CandidateProfileView,
    weights: MatchWeights = WEIGHTS,
) -> MatchResult:
    matched_required = job.required & candidate.skills
    matched_nice = job.nice & candidate.skills
    required_fit = len(matched_required) / len(job.required) if job.required else 1.0

    raw = [
        ("required_skills", weights.required_skills, required_fit),
        (
            "experience",
            weights.experience,
            experience_fit(candidate.experience, job.min_exp, job.max_exp, weights),
        ),
        ("location", weights.location, location_fit(job, candidate, weights)),
        ("job_type", weights.job_type, job_type_fit(job, candidate)),
    ]
    if job.nice:
        raw.insert(1, ("nice_skills", weights.nice_skills, len(matched_nice) / len(job.nice)))

    total_weight = sum(weight for _, weight, _ in raw)
    scale = 100.0 / total_weight
    components = tuple(
        Component(key, weight * scale, fit, weight * scale * fit) for key, weight, fit in raw
    )
    return MatchResult(
        score=integer_score(raw, total_weight),
        components=components,
        matched_required=matched_required,
        missing_required=job.required - candidate.skills,
        matched_nice=matched_nice,
        extra_skills=candidate.skills - job.required - job.nice,
    )


def integer_score(raw: list[tuple[str, float, float]], total_weight: float) -> int:
    """Round half up to whole points. The SQL shortlist (repositories/sql_score.py) repeats
    this exact arithmetic, including the 6-decimal round that absorbs float noise."""
    weighted = sum(weight * fit for _, weight, fit in raw)
    return int(round(weighted * 100.0 / total_weight, 6) + 0.5)


def sort_key(item_id: int, result: MatchResult) -> tuple[int, int, int]:
    """Total order used for ranking: score, then required matches, then id. Stable for paging."""
    return (-result.score, -len(result.matched_required), item_id)
