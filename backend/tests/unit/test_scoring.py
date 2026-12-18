import pytest

from app.services.matching.explain import build_reasons, summary_line
from app.services.matching.scoring import (
    CandidateProfileView,
    JobProfile,
    experience_fit,
    score_match,
    sort_key,
)
from app.services.matching.weights import WEIGHTS, MatchWeights

PYTHON, REACT, SQL, JAVASCRIPT, DOCKER = 1, 2, 3, 4, 5
NAMES = {PYTHON: "Python", REACT: "React", SQL: "SQL", JAVASCRIPT: "JavaScript", DOCKER: "Docker"}
BERLIN, PARIS = 10, 11


def make_job(**overrides) -> JobProfile:
    values = dict(  # noqa: C408
        required=frozenset({PYTHON, REACT, SQL}),
        nice=frozenset(),
        min_exp=0,
        max_exp=2,
        location_id=BERLIN,
        is_remote=False,
        job_type="job",
    )
    values.update(overrides)
    return JobProfile(**values)


def make_candidate(**overrides) -> CandidateProfileView:
    values = dict(  # noqa: C408
        skills=frozenset({PYTHON, REACT, SQL}),
        experience=1.0,
        location_ids=frozenset({BERLIN}),
        job_type_pref="job",
    )
    values.update(overrides)
    return CandidateProfileView(**values)


def component(result, key):
    return next(c for c in result.components if c.key == key)


def test_weights_sum_to_100():
    total = (
        WEIGHTS.required_skills
        + WEIGHTS.nice_skills
        + WEIGHTS.experience
        + WEIGHTS.location
        + WEIGHTS.job_type
    )
    assert total == 100


def test_perfect_match_scores_100():
    result = score_match(
        make_job(nice=frozenset({DOCKER})),
        make_candidate(skills=frozenset({PYTHON, REACT, SQL, DOCKER})),
    )
    assert result.score == 100
    assert not result.missing_required


def test_assignment_example():
    """Job needs Python, React, SQL for 0-2 years. Candidate has Python, React, JavaScript, SQL."""
    job = make_job(is_remote=True)
    candidate = make_candidate(skills=frozenset({PYTHON, REACT, JAVASCRIPT, SQL}))
    result = score_match(job, candidate)
    assert result.matched_required == {PYTHON, REACT, SQL}
    assert result.extra_skills == {JAVASCRIPT}
    assert result.score == 100
    reasons = build_reasons(result, job, candidate, NAMES)
    assert reasons[0] == "Matched 3 of 3 required skills: Python, React, SQL."
    assert "Also lists JavaScript." in reasons
    assert "fits the 0-2 years range" in " ".join(reasons)
    assert summary_line(result, job) == "Score 100: 3/3 required skills, experience fits."


def test_no_skill_overlap_loses_all_skill_points():
    result = score_match(make_job(), make_candidate(skills=frozenset({DOCKER})))
    assert component(result, "required_skills").points == 0
    assert result.missing_required == {PYTHON, REACT, SQL}
    assert result.score == 39  # 35 points of fit (exp, location, type) rescaled over 90


def test_partial_required_coverage_is_proportional():
    result = score_match(make_job(), make_candidate(skills=frozenset({PYTHON})))
    fit = component(result, "required_skills")
    assert fit.fit == pytest.approx(1 / 3)
    assert result.missing_required == {REACT, SQL}


def test_nice_to_have_component_is_dropped_when_job_has_none():
    without = score_match(make_job(), make_candidate())
    assert "nice_skills" not in {c.key for c in without.components}
    assert without.score == 100


def test_nice_to_have_counts_when_present():
    job = make_job(nice=frozenset({DOCKER, JAVASCRIPT}))
    half = score_match(job, make_candidate(skills=frozenset({PYTHON, REACT, SQL, DOCKER})))
    none = score_match(job, make_candidate())
    assert component(half, "nice_skills").fit == 0.5
    assert none.score < half.score < 100


def test_points_add_up_to_the_score():
    result = score_match(make_job(nice=frozenset({DOCKER})), make_candidate(experience=3.5))
    assert round(sum(c.points for c in result.components)) == result.score


@pytest.mark.parametrize(
    ("experience", "expected"),
    [
        (0, 1.0),  # exactly at the minimum
        (2, 1.0),  # exactly at the maximum
        (1.5, 1.0),
        (-0.0, 1.0),
    ],
)
def test_experience_inside_range_is_full_fit(experience, expected):
    assert experience_fit(experience, 0, 2, WEIGHTS) == expected


def test_experience_below_minimum_decays_linearly_to_zero():
    assert experience_fit(3, 4, 6, WEIGHTS) == pytest.approx(1 - 1 / 3)
    assert experience_fit(1, 4, 6, WEIGHTS) == 0.0
    assert experience_fit(0, 10, 12, WEIGHTS) == 0.0  # never negative


def test_experience_above_maximum_decays_to_the_floor():
    assert experience_fit(4.5, 0, 2, WEIGHTS) == pytest.approx(0.75)
    assert experience_fit(7, 0, 2, WEIGHTS) == pytest.approx(0.5)
    assert experience_fit(40, 0, 2, WEIGHTS) == pytest.approx(0.5)  # floor, not zero


def test_custom_weights_change_the_result():
    heavy_experience = MatchWeights(experience=50.0)
    candidate = make_candidate(experience=10)
    assert (
        score_match(make_job(), candidate, heavy_experience).score
        < score_match(make_job(), candidate).score
    )


def test_remote_job_ignores_candidate_locations():
    result = score_match(make_job(is_remote=True), make_candidate(location_ids=frozenset({PARIS})))
    assert component(result, "location").fit == 1.0


def test_location_match_mismatch_and_unknown():
    job = make_job()
    assert component(score_match(job, make_candidate()), "location").fit == 1.0
    assert (
        component(score_match(job, make_candidate(location_ids=frozenset({PARIS}))), "location").fit
        == 0.0
    )
    neutral = score_match(job, make_candidate(location_ids=frozenset()))
    assert component(neutral, "location").fit == WEIGHTS.unknown_preference_fit


@pytest.mark.parametrize(
    ("preference", "job_type", "fit"),
    [
        ("job", "job", 1.0),
        ("either", "internship", 1.0),
        ("internship", "job", 0.0),
        ("job", "internship", 0.0),
    ],
)
def test_job_type_fit(preference, job_type, fit):
    result = score_match(make_job(job_type=job_type), make_candidate(job_type_pref=preference))
    assert component(result, "job_type").fit == fit


def test_job_without_required_skills_does_not_divide_by_zero():
    result = score_match(make_job(required=frozenset()), make_candidate())
    assert component(result, "required_skills").fit == 1.0


def test_score_is_always_between_0_and_100():
    worst = score_match(
        make_job(job_type="internship", min_exp=20, max_exp=25),
        make_candidate(
            skills=frozenset(), experience=0, location_ids=frozenset({PARIS}), job_type_pref="job"
        ),
    )
    assert worst.score == 0
    assert 0 <= score_match(make_job(), make_candidate()).score <= 100


def test_sort_key_breaks_ties_by_required_matches_then_id():
    job = make_job()
    a = score_match(job, make_candidate())
    keys = sorted([sort_key(7, a), sort_key(3, a), sort_key(5, a)])
    assert [k[2] for k in keys] == [3, 5, 7]
    fewer = score_match(job, make_candidate(skills=frozenset({PYTHON, REACT})))
    assert sort_key(1, a) < sort_key(1, fewer)


def test_reasons_explain_gaps():
    job = make_job(nice=frozenset({DOCKER}), min_exp=4, max_exp=6)
    candidate = make_candidate(
        skills=frozenset({PYTHON, JAVASCRIPT}),
        experience=3.0,
        location_ids=frozenset({PARIS}),
        job_type_pref="internship",
    )
    text = " ".join(build_reasons(score_match(job, candidate), job, candidate, NAMES))
    assert "Matched 1 of 3 required skills: Python." in text
    assert "Missing: React, SQL." in text
    assert "1 year below the 4-6 years" in text
    assert "outside the preferred locations" in text
    assert "Prefers internship" in text


def test_reasons_note_overqualification_and_many_extras():
    job = make_job(is_remote=True)
    extras = frozenset(range(100, 108))
    candidate = make_candidate(skills=frozenset({PYTHON, REACT, SQL}) | extras, experience=9)
    names = {**NAMES, **{i: f"Skill {i}" for i in extras}}
    text = " ".join(build_reasons(score_match(job, candidate), job, candidate, names))
    assert "over-qualified" in text
    assert "and 3 more." in text
