"""Every tunable number in the matching algorithm lives here. See docs/MATCHING.md."""

from dataclasses import dataclass


@dataclass(frozen=True)
class MatchWeights:
    required_skills: float = 55.0
    nice_skills: float = 10.0
    experience: float = 15.0
    location: float = 10.0
    job_type: float = 10.0

    # Experience: how quickly the fit drops outside the job's range.
    under_experience_tolerance_years: float = 3.0  # fit reaches 0 this far below the minimum
    over_experience_tolerance_years: float = 5.0  # fit reaches its floor this far above the maximum
    over_experience_floor: float = 0.5  # over-qualified is a weaker fit, not a disqualifier

    # Partial credit when the candidate gave no preference to compare against.
    unknown_preference_fit: float = 0.5


WEIGHTS = MatchWeights()
