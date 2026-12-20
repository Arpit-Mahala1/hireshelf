"""Generate a realistic dataset.

    python -m scripts.seed --db hireshelf.db --candidates 100000 --jobs 10000 --reset
    python -m scripts.seed --db data/demo.db --candidates 2000 --jobs 500 --reset --demo-accounts

Candidates and jobs are built from role archetypes (app/data/seed_profiles.py), so skills
cluster the way real ones do: a backend developer has Python and SQL far more often than
Figma. Bulk users get an unusable password hash and cannot sign in. Only the demo and
load-test accounts have real passwords.
"""

import argparse
import os
import random
import sys
import time
from datetime import UTC, datetime, timedelta
from itertools import product
from pathlib import Path

os.environ.setdefault("JWT_SECRET", "seed-script-never-signs-tokens-0123456789")

from alembic.config import Config  # noqa: E402
from sqlalchemy import Engine, func, insert, select, text  # noqa: E402

from alembic import command  # noqa: E402
from app.core.db import make_engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.data.locations import LOCATIONS  # noqa: E402
from app.data.seed_people import (  # noqa: E402
    COMPANY_PREFIXES,
    COMPANY_SUFFIXES,
    FIRST_NAMES,
    LAST_NAMES,
)
from app.data.seed_profiles import (  # noqa: E402
    ARCHETYPES,
    GENERAL_SKILLS,
    SENIORITY,
    SPOKEN_LANGUAGES,
    SPOKEN_WEIGHTS,
    Archetype,
)
from app.data.skills import SKILL_GROUPS  # noqa: E402
from app.models import (  # noqa: E402
    Application,
    CandidateLocation,
    CandidateProfile,
    CandidateSkill,
    Conversation,
    Job,
    JobSkill,
    Location,
    Message,
    Skill,
    User,
)
from app.repositories.reference import add_missing_skills  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]
UNUSABLE_HASH = "!"  # never matches a password, so seeded bulk users cannot log in
REFERENCE_DATE = datetime(2026, 12, 1, tzinfo=UTC)
CHUNK = 20_000

DEMO_CANDIDATE = ("demo.candidate@example.com", "demo-candidate-2026")
DEMO_EMPLOYER = ("demo.employer@example.com", "demo-employer-2026")
LOADTEST_PASSWORD = "loadtest-password-2026"  # noqa: S105 - local load-test accounts only

PRIORITY_CITIES = (
    "Bengaluru",
    "Mumbai",
    "Hyderabad",
    "Pune",
    "Chennai",
    "New Delhi",
    "London",
    "New York",
    "San Francisco",
    "Gurugram",
    "Berlin",
    "Toronto",
    "Noida",
    "Singapore",
    "Seattle",
    "Austin",
    "Kolkata",
    "Amsterdam",
    "Sydney",
    "Dublin",
    "Ahmedabad",
    "Boston",
    "Chicago",
    "Paris",
)
EXPERIENCE_BINS = ((0, 1, 30), (1, 3, 28), (3, 6, 22), (6, 10, 12), (10, 20, 8))


def chunked(rows: list[dict], size: int = CHUNK):
    for start in range(0, len(rows), size):
        yield rows[start : start + size]


def bulk_insert(conn, model, rows: list[dict]) -> None:
    for chunk in chunked(rows):
        conn.execute(insert(model), chunk)


class Generator:
    def __init__(self, rng: random.Random, skill_ids: dict[str, int], location_ids: list[int]):
        self.rng = rng
        self.skill_ids = skill_ids
        order = {name: i for i, name in enumerate(PRIORITY_CITIES)}
        by_priority = sorted(
            range(len(LOCATIONS)), key=lambda i: order.get(LOCATIONS[i][0], 999 + i)
        )
        self.locations = [location_ids[i] for i in by_priority]
        self.location_weights = [1 / (rank + 1) ** 0.8 for rank in range(len(self.locations))]
        self.archetype_weights = [a.weight for a in ARCHETYPES]
        self.skill_names = {sid: name for name, sid in skill_ids.items()}

    def archetype(self) -> Archetype:
        return self.rng.choices(ARCHETYPES, self.archetype_weights)[0]

    def location(self) -> int:
        return self.rng.choices(self.locations, self.location_weights)[0]

    def locations_for_candidate(self) -> list[int]:
        count = self.rng.choices([0, 1, 2, 3], [12, 50, 28, 10])[0]
        chosen: list[int] = []
        while len(chosen) < count:
            pick = self.location()
            if pick not in chosen:
                chosen.append(pick)
        return chosen

    def experience(self) -> float:
        low, high, _ = self.rng.choices(EXPERIENCE_BINS, [b[2] for b in EXPERIENCE_BINS])[0]
        return round(self.rng.uniform(low, high) * 2) / 2

    def candidate_skills(self, archetype: Archetype, experience: float) -> dict[int, float | None]:
        rng = self.rng
        names = [s for s in archetype.core if rng.random() < 0.85]
        if len(names) < 2:
            names = list(archetype.core[:2])
        names += rng.sample(archetype.common, min(len(archetype.common), rng.randint(1, 6)))
        names += rng.sample(GENERAL_SKILLS, rng.choice([0, 0, 1, 2]))
        group = SKILL_GROUPS[archetype.group]
        names += rng.sample(group, rng.choice([0, 0, 0, 1, 1, 2]))
        names += rng.choices(SPOKEN_LANGUAGES, SPOKEN_WEIGHTS, k=rng.choice([0, 0, 0, 1, 1, 2]))
        if rng.random() < 0.08:  # someone moving between fields
            other = self.archetype()
            names += rng.sample(other.core, min(2, len(other.core)))
        skills: dict[int, float | None] = {}
        for name in dict.fromkeys(names):
            years = None
            if experience >= 0.5 and rng.random() < 0.65:
                years = round(rng.uniform(0.5, min(experience, 10)) * 2) / 2
            skills[self.skill_ids[name]] = years
        return skills

    def job_skills(self, archetype: Archetype, senior: bool) -> dict[int, bool]:
        rng = self.rng
        required = rng.sample(archetype.core, rng.randint(2, min(4, len(archetype.core))))
        extra = rng.randint(0, 1) + (1 if senior else 0)
        required += rng.sample([s for s in archetype.common if s not in required], extra)
        pool = [s for s in archetype.common if s not in required]
        nice_count = 0 if rng.random() < 0.35 else rng.randint(1, 3)
        nice = rng.sample(pool, min(nice_count, len(pool)))
        flags = {self.skill_ids[name]: True for name in required}
        flags.update({self.skill_ids[name]: False for name in nice})
        if rng.random() < 0.3:  # an occasional less common skill from the same field
            flags.setdefault(self.skill_ids[rng.choice(SKILL_GROUPS[archetype.group])], False)
        if rng.random() < 0.1:
            language = rng.choices(SPOKEN_LANGUAGES, SPOKEN_WEIGHTS)[0]
            flags.setdefault(self.skill_ids[language], False)
        return flags


def description(
    company: str, archetype: Archetype, title: str, required: list[str], senior: bool
) -> str:
    stack = ", ".join(required[:4])
    closing = (
        "You will mentor teammates and help shape how we work."
        if senior
        else "You will pair with experienced teammates and own small pieces of work early."
    )
    return (
        f"{company} is hiring a {title} to {archetype.summary}. Day to day you will work with "
        f"{stack}. {closing} We review work together and keep process light."
    )


def seed_reference(conn) -> tuple[dict[str, int], list[int]]:
    add_missing_skills(conn)
    if conn.execute(select(Location.id).limit(1)).first() is None:
        bulk_insert(
            conn,
            Location,
            [{"city": c, "region": r, "country": k} for c, r, k in LOCATIONS],
        )
    skill_ids = {name: sid for sid, name in conn.execute(select(Skill.id, Skill.name))}
    location_ids = [r[0] for r in conn.execute(select(Location.id).order_by(Location.id))]
    return skill_ids, location_ids


def company_names(count: int, rng: random.Random) -> list[str]:
    combos = [f"{p} {s}" for p, s in product(COMPANY_PREFIXES, COMPANY_SUFFIXES)]
    rng.shuffle(combos)
    return [
        combos[i % len(combos)] + ("" if i < len(combos) else f" {i // len(combos) + 1}")
        for i in range(count)
    ]


def build_demo(gen: Generator, next_user_id: int, next_job_id: int):
    """The two documented demo accounts, plus a few jobs that show the matching clearly."""
    ids = gen.skill_ids
    bengaluru = gen.locations[0]  # PRIORITY_CITIES starts with Bengaluru
    employer_id, candidate_id = next_user_id, next_user_id + 1
    users = [
        {
            "id": employer_id,
            "email": DEMO_EMPLOYER[0],
            "role": "employer",
            "password_hash": hash_password(DEMO_EMPLOYER[1]),
            "created_at": REFERENCE_DATE,
        },
        {
            "id": candidate_id,
            "email": DEMO_CANDIDATE[0],
            "role": "candidate",
            "password_hash": hash_password(DEMO_CANDIDATE[1]),
            "created_at": REFERENCE_DATE,
        },
    ]
    specs = [
        ("Junior Full Stack Developer", ["Python", "React", "SQL"], ["Docker"], 0, 2, "job", False),
        (
            "Frontend Developer",
            ["JavaScript", "React", "CSS"],
            ["TypeScript", "Jest"],
            1,
            3,
            "job",
            False,
        ),
        (
            "Backend Engineer",
            ["Python", "PostgreSQL", "REST APIs"],
            ["Redis", "AWS"],
            3,
            6,
            "job",
            False,
        ),
        ("Software Engineering Intern", ["Python", "Git"], ["SQL"], 0, 1, "internship", False),
        (
            "Data Analyst",
            ["SQL", "Excel", "Data Visualization"],
            ["Python", "Tableau"],
            0,
            3,
            "job",
            True,
        ),
        (
            "Senior Platform Engineer",
            ["Kubernetes", "Terraform", "Linux"],
            ["Go"],
            6,
            10,
            "job",
            True,
        ),
    ]
    jobs, links = [], []
    for offset, (title, required, nice, low, high, kind, remote) in enumerate(specs):
        job_id = next_job_id + offset
        jobs.append(
            {
                "id": job_id,
                "employer_id": employer_id,
                "title": title,
                "company": "Northwind Labs",
                "description": f"Northwind Labs is hiring for {title}. You will work with {', '.join(required)}. "
                "This listing is part of the demo data.",
                "location_id": None if remote else bengaluru,
                "job_type": kind,
                "is_remote": remote,
                "min_exp": low,
                "max_exp": high,
                "status": "open",
                "required_count": len(required),
                "nice_count": len(nice),
                "created_at": REFERENCE_DATE - timedelta(days=offset + 1),
                "updated_at": REFERENCE_DATE,
            }
        )
        links += [{"job_id": job_id, "skill_id": ids[s], "is_required": True} for s in required]
        links += [{"job_id": job_id, "skill_id": ids[s], "is_required": False} for s in nice]
    profile = {
        "user_id": candidate_id,
        "full_name": "Asha Verma",
        "total_experience_years": 1.0,
        "job_type_pref": "either",
        "created_at": REFERENCE_DATE,
        "updated_at": REFERENCE_DATE,
    }
    skills = {"Python": 1.0, "React": 1.0, "JavaScript": 1.5, "SQL": 0.5, "Git": 1.0}
    return users, jobs, links, profile, skills, bengaluru


def add_demo_activity(conn, skill_ids: dict[str, int]) -> None:
    """A few applications and one unread message, so the new screens are not empty.

    The demo candidate has applied to the internship (job 4). Job 1 is left for them to
    apply to during a demo, and already has three generated applicants.
    """
    demo_candidate, demo_job, intern_job = 1, 1, 4
    required = [skill_ids[name] for name in ("Python", "React", "SQL")]
    applicants = conn.execute(
        select(CandidateSkill.candidate_id)
        .where(CandidateSkill.skill_id.in_(required), CandidateSkill.candidate_id != demo_candidate)
        .group_by(CandidateSkill.candidate_id)
        .having(func.count() >= 2)
        .order_by(CandidateSkill.candidate_id)
        .limit(3)
    ).scalars()
    notes = (
        "I have built two React projects with a Python API and would like to hear more.",
        "Available to start next month. Happy to share sample work.",
        "",
    )
    rows = [
        {
            "job_id": demo_job,
            "candidate_id": candidate_id,
            "status": "applied",
            "cover_note": note,
            "created_at": REFERENCE_DATE - timedelta(hours=offset),
            "updated_at": REFERENCE_DATE - timedelta(hours=offset),
        }
        for offset, (candidate_id, note) in enumerate(zip(applicants, notes, strict=False), 1)
    ]
    rows.append(
        {
            "job_id": intern_job,
            "candidate_id": demo_candidate,
            "status": "shortlisted",
            "cover_note": "I use Python and Git in my own projects and want to learn on a team.",
            "created_at": REFERENCE_DATE - timedelta(days=1),
            "updated_at": REFERENCE_DATE,
        }
    )
    bulk_insert(conn, Application, rows)
    conversation_id = conn.execute(
        insert(Conversation).values(
            job_id=intern_job,
            candidate_id=demo_candidate,
            created_at=REFERENCE_DATE,
            last_message_at=REFERENCE_DATE,
        )
    ).inserted_primary_key[0]
    conn.execute(
        insert(Message).values(
            conversation_id=conversation_id,
            sender_role="employer",
            body="Hi Asha, we liked your application. Are you free for a short call this week?",
            created_at=REFERENCE_DATE,
        )
    )


def seed(
    engine: Engine,
    candidates: int,
    jobs: int,
    employers: int,
    loadtest_users: int,
    demo: bool,
    rng: random.Random,
) -> None:
    started = time.perf_counter()
    with engine.begin() as conn:
        skill_ids, location_ids = seed_reference(conn)
        gen = Generator(rng, skill_ids, location_ids)
        user_rows: list[dict] = []
        next_user = 1
        next_job = 1

        demo_profile = None
        if demo:
            users, demo_jobs, demo_links, demo_profile, demo_skills, home = build_demo(
                gen, next_user, next_job
            )
            user_rows += users
            next_user += len(users)
            next_job += len(demo_jobs)
            bulk_insert(conn, User, users)
            bulk_insert(conn, Job, demo_jobs)
            bulk_insert(conn, JobSkill, demo_links)
            cand_id = conn.execute(
                insert(CandidateProfile).values(**demo_profile)
            ).inserted_primary_key[0]
            bulk_insert(
                conn,
                CandidateSkill,
                [
                    {"candidate_id": cand_id, "skill_id": skill_ids[n], "years": y}
                    for n, y in demo_skills.items()
                ],
            )
            bulk_insert(conn, CandidateLocation, [{"candidate_id": cand_id, "location_id": home}])
            user_rows = []

        # Employers and their jobs.
        companies = company_names(employers, rng)
        employer_ids, employer_rows = [], []
        real_hash = hash_password(LOADTEST_PASSWORD) if loadtest_users else None
        loadtest_employers = min(max(loadtest_users // 5, 1), employers) if loadtest_users else 0
        for i in range(employers):
            is_load = i < loadtest_employers
            employer_ids.append(next_user)
            employer_rows.append(
                {
                    "id": next_user,
                    "email": (
                        f"loadtest.employer{i}@example.com"
                        if is_load
                        else f"hiring{i}@seed.example.com"
                    ),
                    "password_hash": real_hash if is_load else UNUSABLE_HASH,
                    "role": "employer",
                    "created_at": REFERENCE_DATE,
                }
            )
            next_user += 1
        bulk_insert(conn, User, employer_rows)

        job_rows, link_rows = [], []
        for _ in range(jobs):
            archetype = gen.archetype()
            level = rng.choices(SENIORITY, [s[4] for s in SENIORITY])[0]
            _label, prefix, low, high, _w, internship = level
            title = (
                f"{archetype_title(rng, archetype)} Intern"
                if internship
                else f"{prefix} {archetype_title(rng, archetype)}".strip()
            )
            owner = rng.randrange(employers)
            flags = gen.job_skills(archetype, senior=level[0] in ("senior", "lead"))
            required_names = [gen.skill_names[sid] for sid, is_req in flags.items() if is_req]
            remote = rng.random() < 0.22
            created = REFERENCE_DATE - timedelta(days=rng.randint(0, 90), hours=rng.randint(0, 23))
            job_rows.append(
                {
                    "id": next_job,
                    "employer_id": employer_ids[owner],
                    "title": title,
                    "company": companies[owner],
                    "description": description(
                        companies[owner],
                        archetype,
                        title,
                        required_names,
                        level[0] in ("senior", "lead"),
                    ),
                    "location_id": None if remote else gen.location(),
                    "job_type": "internship" if internship else "job",
                    "is_remote": remote,
                    "min_exp": low,
                    "max_exp": high,
                    "status": "open" if rng.random() < 0.94 else "closed",
                    "required_count": sum(flags.values()),
                    "nice_count": len(flags) - sum(flags.values()),
                    "created_at": created,
                    "updated_at": created,
                }
            )
            link_rows += [
                {"job_id": next_job, "skill_id": sid, "is_required": req}
                for sid, req in flags.items()
            ]
            next_job += 1
        bulk_insert(conn, Job, job_rows)
        bulk_insert(conn, JobSkill, link_rows)
        print(f"  jobs: {len(job_rows):,} ({len(link_rows):,} skill links)")

        # Candidates.
        user_rows, profile_rows, skill_rows, location_rows = [], [], [], []
        profile_id = (
            conn.execute(
                select(CandidateProfile.id).order_by(CandidateProfile.id.desc()).limit(1)
            ).scalar()
            or 0
        )
        for i in range(candidates):
            archetype = gen.archetype()
            experience = gen.experience()
            is_load = i < loadtest_users
            user_rows.append(
                {
                    "id": next_user,
                    "email": (
                        f"loadtest.candidate{i}@example.com"
                        if is_load
                        else f"candidate{i}@seed.example.com"
                    ),
                    "password_hash": real_hash if is_load else UNUSABLE_HASH,
                    "role": "candidate",
                    "created_at": REFERENCE_DATE,
                }
            )
            pref_weights = [40, 35, 25] if experience <= 1 else [80, 2, 18]
            profile_id += 1
            profile_rows.append(
                {
                    "id": profile_id,
                    "user_id": next_user,
                    "full_name": f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}",
                    "total_experience_years": experience,
                    "job_type_pref": rng.choices(["job", "internship", "either"], pref_weights)[0],
                    "created_at": REFERENCE_DATE,
                    "updated_at": REFERENCE_DATE,
                }
            )
            next_user += 1
            for sid, years in gen.candidate_skills(archetype, experience).items():
                skill_rows.append({"candidate_id": profile_id, "skill_id": sid, "years": years})
            for loc in gen.locations_for_candidate():
                location_rows.append({"candidate_id": profile_id, "location_id": loc})
        bulk_insert(conn, User, user_rows)
        bulk_insert(conn, CandidateProfile, profile_rows)
        bulk_insert(conn, CandidateSkill, skill_rows)
        bulk_insert(conn, CandidateLocation, location_rows)
        print(f"  candidates: {len(profile_rows):,} ({len(skill_rows):,} skill links)")
        if demo:
            add_demo_activity(conn, skill_ids)

    with engine.connect() as conn:
        conn.execute(text("ANALYZE"))  # gives the query planner real row counts
        conn.execute(text("PRAGMA wal_checkpoint(TRUNCATE)"))
    print(f"  done in {time.perf_counter() - started:.1f}s")


def archetype_title(rng: random.Random, archetype: Archetype) -> str:
    return rng.choice(archetype.titles)


def migrate(db_path: Path) -> None:
    os.environ["DATABASE_URL"] = f"sqlite:///{db_path}"
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(config, "head")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed a Hireshelf database with generated data.")
    parser.add_argument("--db", default="hireshelf.db", help="SQLite file to create or fill")
    parser.add_argument("--candidates", type=int, default=100_000)
    parser.add_argument("--jobs", type=int, default=10_000)
    parser.add_argument("--employers", type=int, help="default: one per 12 jobs")
    parser.add_argument("--seed", type=int, default=42, help="random seed for repeatable data")
    parser.add_argument(
        "--demo-accounts", action="store_true", help="add the documented demo logins"
    )
    parser.add_argument(
        "--loadtest-users",
        type=int,
        default=0,
        help="give the first N candidates (and N/5 employers) real passwords",
    )
    parser.add_argument("--reset", action="store_true", help="delete the database file first")
    args = parser.parse_args(argv)

    db_path = Path(args.db).resolve()
    if args.reset:
        for suffix in ("", "-wal", "-shm"):
            Path(f"{db_path}{suffix}").unlink(missing_ok=True)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"Seeding {db_path}")
    migrate(db_path)
    engine = make_engine(f"sqlite:///{db_path}")
    employers = args.employers or max(args.jobs // 12, 1)
    seed(
        engine,
        args.candidates,
        args.jobs,
        employers,
        args.loadtest_users,
        args.demo_accounts,
        random.Random(args.seed),
    )
    engine.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main())
