"""Bulk test data written straight to the database (much faster than going through the API)."""

import random
from datetime import UTC, datetime

from sqlalchemy import Engine, insert, select

from app.models import (
    CandidateLocation,
    CandidateProfile,
    CandidateSkill,
    Job,
    JobSkill,
    Skill,
    User,
)

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def draw_skills(rng: random.Random, pool: list[int], count: int, exclude=()) -> list[int]:
    """Pick distinct skills with a popularity skew, as in real data (a few skills dominate)."""
    weights = [1 / (rank + 1) for rank in range(len(pool))]
    chosen: list[int] = []
    while len(chosen) < count:
        pick = rng.choices(pool, weights)[0]
        if pick not in chosen and pick not in exclude:
            chosen.append(pick)
    return chosen


FAKE_HASH = "not-a-real-hash"


def populate(
    engine: Engine,
    candidates: int,
    jobs: int,
    seed: int = 7,
    skill_pool: int = 40,
    location_pool: int = 8,
) -> dict:
    """Create random but reproducible candidates and jobs. Returns the ids that were created."""
    rng = random.Random(seed)
    with engine.begin() as conn:
        pool = [r[0] for r in conn.execute(select(Skill.id).order_by(Skill.id).limit(skill_pool))]
        employer_id = conn.execute(
            insert(User).values(
                email="bulk-employer@example.com",
                password_hash=FAKE_HASH,
                role="employer",
                created_at=NOW,
            )
        ).inserted_primary_key[0]

        candidate_ids, skill_rows, location_rows = [], [], []
        for i in range(candidates):
            user_id = conn.execute(
                insert(User).values(
                    email=f"bulk{i}@example.com",
                    password_hash=FAKE_HASH,
                    role="candidate",
                    created_at=NOW,
                )
            ).inserted_primary_key[0]
            cid = conn.execute(
                insert(CandidateProfile).values(
                    user_id=user_id,
                    full_name=f"Candidate {i}",
                    total_experience_years=round(rng.uniform(0, 12), 1),
                    job_type_pref=rng.choice(["job", "internship", "either"]),
                    created_at=NOW,
                    updated_at=NOW,
                )
            ).inserted_primary_key[0]
            candidate_ids.append(cid)
            for sid in draw_skills(rng, pool, rng.randint(3, 10)):
                skill_rows.append(
                    {"candidate_id": cid, "skill_id": sid, "years": rng.choice([None, 1, 2, 4])}
                )
            for loc in rng.sample(range(1, location_pool + 1), rng.randint(0, 3)):
                location_rows.append({"candidate_id": cid, "location_id": loc})
        if skill_rows:
            conn.execute(insert(CandidateSkill), skill_rows)
        if location_rows:
            conn.execute(insert(CandidateLocation), location_rows)

        job_ids, job_skill_rows = [], []
        for i in range(jobs):
            required = draw_skills(rng, pool, rng.randint(1, 4))
            nice = draw_skills(rng, pool, rng.randint(0, 3), exclude=required)
            low = rng.randint(0, 6)
            remote = rng.random() < 0.2
            jid = conn.execute(
                insert(Job).values(
                    employer_id=employer_id,
                    title=f"Job {i}",
                    company="Bulk Co",
                    description="Generated for tests.",
                    location_id=None if remote else rng.randint(1, location_pool),
                    job_type=rng.choice(["job", "internship"]),
                    is_remote=remote,
                    min_exp=low,
                    max_exp=low + rng.randint(0, 4),
                    status="open" if rng.random() < 0.9 else "closed",
                    required_count=len(required),
                    nice_count=len(nice),
                    created_at=NOW,
                    updated_at=NOW,
                )
            ).inserted_primary_key[0]
            job_ids.append(jid)
            job_skill_rows += [
                {"job_id": jid, "skill_id": s, "is_required": True} for s in required
            ]
            job_skill_rows += [{"job_id": jid, "skill_id": s, "is_required": False} for s in nice]
        if job_skill_rows:
            conn.execute(insert(JobSkill), job_skill_rows)
    return {
        "candidate_ids": candidate_ids,
        "job_ids": job_ids,
        "skill_pool": pool,
        "employer_id": employer_id,
    }
