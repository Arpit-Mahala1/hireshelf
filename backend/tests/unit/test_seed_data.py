from app.data.locations import LOCATIONS
from app.data.seed_profiles import ARCHETYPES, GENERAL_SKILLS
from app.data.skills import SKILL_GROUPS, SKILLS


def test_skill_catalog_has_no_duplicates_and_all_names_fit_validation():
    import re

    from app.schemas.common import SKILL_NAME_PATTERN

    lowered = [s.lower() for s in SKILLS]
    assert len(lowered) == len(set(lowered))
    assert all(re.match(SKILL_NAME_PATTERN, s) for s in SKILLS)


def test_locations_are_unique():
    assert len(LOCATIONS) == len(set(LOCATIONS))


def test_every_archetype_skill_exists_in_the_catalog():
    known = set(SKILLS)
    for archetype in ARCHETYPES:
        for skill in (*archetype.core, *archetype.common):
            assert skill in known, f"{archetype.name}: {skill}"
    assert set(GENERAL_SKILLS) <= known


def test_every_category_feeds_the_generated_data():
    # A category nobody draws from would leave its skills on no profile and no job.
    drawn = {a.group for a in ARCHETYPES} | {"Workplace and soft skills"}
    assert drawn == set(SKILL_GROUPS)
