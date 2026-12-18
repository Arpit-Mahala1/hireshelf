"""Load test for a LOCAL Hireshelf instance seeded with scripts/seed.py --loadtest-users.

    # terminal 1: the app against the full 100k / 10k database, rate limits raised
    SEARCH_RATE_LIMIT=100000/minute AUTH_RATE_LIMIT=100000/minute LOGIN_FAILURES_PER_ACCOUNT=1000 \\
      DATABASE_URL=sqlite:///./data/full.db JWT_SECRET=... \\
      uvicorn app.main:app --workers 4 --no-server-header

    # terminal 2
    locust -f locustfile.py --host http://127.0.0.1:8000 --headless -u 50 -r 10 -t 2m --csv loadtest

Never point this at the deployed demo site: that is a shared free-tier server and the rate
limits there are meant to stop exactly this traffic.

Virtual users sign in once and keep their token, as a browser session would. Candidates
spend most of their time searching; employers browse their jobs and rank candidates.
"""

import itertools
import os
import random

from locust import HttpUser, between, task

PASSWORD = os.environ.get("LOADTEST_PASSWORD", "loadtest-password-2026")
CANDIDATE_ACCOUNTS = int(os.environ.get("LOADTEST_CANDIDATES", "50"))
EMPLOYER_ACCOUNTS = int(os.environ.get("LOADTEST_EMPLOYERS", "10"))
# Seconds a virtual user pauses between actions. Set both to 0 to find the saturation point.
THINK_MIN = float(os.environ.get("LOADTEST_THINK_MIN", "0.5"))
THINK_MAX = float(os.environ.get("LOADTEST_THINK_MAX", "2"))

JOB_TYPES = ["job", "internship"]
SKILL_SETS = [
    ["Python", "SQL"],
    ["JavaScript", "React"],
    ["Java", "Spring Boot", "SQL"],
    ["Figma", "UI Design"],
    ["Excel", "SQL", "Tableau"],
    ["Docker", "Kubernetes", "AWS"],
]

_candidate_ids = itertools.count()
_employer_ids = itertools.count()


class Account(HttpUser):
    abstract = True
    wait_time = between(THINK_MIN, THINK_MAX)

    def sign_in(self, email: str) -> None:
        with self.client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": PASSWORD},
            name="POST /auth/login",
            catch_response=True,
        ) as response:
            if response.status_code != 200:
                response.failure(f"login failed for {email}: {response.status_code}")
                self.stop()
                return
            token = response.json()["access_token"]
        self.client.headers["Authorization"] = f"Bearer {token}"


class Candidate(Account):
    weight = 8

    def on_start(self) -> None:
        index = next(_candidate_ids) % CANDIDATE_ACCOUNTS
        self.sign_in(f"loadtest.candidate{index}@example.com")
        self.job_ids: list[int] = []

    @task(6)
    def search_with_profile_skills(self) -> None:
        self.search({"page": random.randint(1, 3), "page_size": 20})

    @task(3)
    def search_with_filters(self) -> None:
        params: dict = {"skills": random.choice(SKILL_SETS), "page_size": 20}
        if random.random() < 0.5:
            params["job_type"] = random.choice(JOB_TYPES)
        if random.random() < 0.3:
            params["remote"] = "true"
        self.search(params)

    def search(self, params: dict) -> None:
        with self.client.get(
            "/api/v1/jobs/search", params=params, name="GET /jobs/search", catch_response=True
        ) as response:
            if response.status_code != 200:
                response.failure(f"search returned {response.status_code}")
                return
            self.job_ids = [item["job"]["id"] for item in response.json()["items"]]

    @task(3)
    def open_a_job(self) -> None:
        if self.job_ids:
            self.client.get(f"/api/v1/jobs/{random.choice(self.job_ids)}", name="GET /jobs/{id}")

    @task(1)
    def view_profile(self) -> None:
        self.client.get("/api/v1/candidates/me", name="GET /candidates/me")

    @task(1)
    def skill_catalogue(self) -> None:
        self.client.get("/api/v1/skills", name="GET /skills")


class Employer(Account):
    weight = 2

    def on_start(self) -> None:
        index = next(_employer_ids) % EMPLOYER_ACCOUNTS
        self.sign_in(f"loadtest.employer{index}@example.com")
        self.job_ids: list[int] = []

    @task(2)
    def list_my_jobs(self) -> None:
        response = self.client.get(
            "/api/v1/jobs/mine", params={"page_size": 50}, name="GET /jobs/mine"
        )
        if response.status_code == 200:
            self.job_ids = [job["id"] for job in response.json()["items"]]

    @task(5)
    def rank_candidates(self) -> None:
        if not self.job_ids:
            self.list_my_jobs()
            return
        self.client.get(
            f"/api/v1/jobs/{random.choice(self.job_ids)}/candidates",
            params={"page": random.randint(1, 3), "page_size": 20},
            name="GET /jobs/{id}/candidates",
        )
