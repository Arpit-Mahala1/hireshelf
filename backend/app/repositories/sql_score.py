"""The scoring formula written as SQL expressions, used to order shortlists.

The Python scorer (services/matching/scoring.py) is the source of truth for what a user sees.
This module repeats the same arithmetic in SQL, with the same weights, so the database can
pick the exact top-N rows instead of an approximation. A test compares the two row by row,
so they cannot drift apart unnoticed.
"""

from sqlalchemy import ColumnElement, Float, Integer, case, cast, func

from app.services.matching.weights import WEIGHTS, MatchWeights


def experience_fit(experience, low, high, w: MatchWeights = WEIGHTS) -> ColumnElement[float]:
    shortfall = (low - experience) / w.under_experience_tolerance_years
    excess = (experience - high) / w.over_experience_tolerance_years
    below = func.max(0.0, 1.0 - shortfall)
    above = 1.0 - (1.0 - w.over_experience_floor) * func.min(1.0, excess)
    return case((experience < low, below), (experience > high, above), else_=1.0)


def total_score(
    required_fit,
    nice_fit,
    has_nice,
    experience_fit_,
    location_fit,
    type_fit,
    w: MatchWeights = WEIGHTS,
) -> ColumnElement[int]:
    """Integer 0-100 score, rounded exactly as scoring.score_match does.

    has_nice is a SQL boolean: jobs without nice-to-have skills drop that component and
    rescale over the remaining 90 points.
    """
    nice_points = case((has_nice, w.nice_skills * nice_fit), else_=0.0)
    raw = (
        w.required_skills * required_fit
        + nice_points
        + w.experience * experience_fit_
        + w.location * location_fit
        + w.job_type * type_fit
    )
    total = case((has_nice, 100.0), else_=100.0 - w.nice_skills)
    return cast(func.round(raw * 100.0 / total, 6) + 0.5, Integer)  # truncation = floor here


def ratio(count, total) -> ColumnElement[float]:
    return cast(count, Float) / total
