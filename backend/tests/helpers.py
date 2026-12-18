"""Small helpers for driving the API in tests."""

import itertools
from dataclasses import dataclass

from fastapi.testclient import TestClient

PASSWORD = "correct-horse-battery"
_counter = itertools.count(1)

DEFAULT_PROFILE = {
    "full_name": "Asha Verma",
    "total_experience_years": 1,
    "job_type_pref": "job",
    "skills": [{"name": "Python"}, {"name": "React"}, {"name": "JavaScript"}, {"name": "SQL"}],
    "location_ids": [],
}


def job_payload(**overrides) -> dict:
    payload = {
        "title": "Junior Full Stack Developer",
        "company": "Northwind Labs",
        "description": "Build features across our React front end and Python API.",
        "required_skills": ["Python", "React", "SQL"],
        "nice_skills": [],
        "min_exp": 0,
        "max_exp": 2,
        "location_id": 1,
        "job_type": "job",
        "is_remote": False,
    }
    payload.update(overrides)
    return payload


@dataclass
class Account:
    client: TestClient
    id: int
    email: str
    token: str

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}

    def get(self, url: str, **kwargs):
        return self.client.get(url, headers=self.headers, **kwargs)

    def post(self, url: str, **kwargs):
        return self.client.post(url, headers=self.headers, **kwargs)

    def put(self, url: str, **kwargs):
        return self.client.put(url, headers=self.headers, **kwargs)

    def patch(self, url: str, **kwargs):
        return self.client.patch(url, headers=self.headers, **kwargs)

    def delete(self, url: str, **kwargs):
        return self.client.delete(url, headers=self.headers, **kwargs)


def register(client: TestClient, role: str, email: str | None = None) -> Account:
    email = email or f"{role}{next(_counter)}@example.com"
    response = client.post(
        "/api/v1/auth/register", json={"email": email, "password": PASSWORD, "role": role}
    )
    assert response.status_code == 201, response.text
    body = response.json()
    return Account(client, body["user"]["id"], email, body["access_token"])


def make_candidate(client: TestClient, profile: dict | None = None) -> Account:
    account = register(client, "candidate")
    response = account.put("/api/v1/candidates/me", json=profile or DEFAULT_PROFILE)
    assert response.status_code == 200, response.text
    return account


def make_job(employer: Account, **overrides) -> dict:
    response = employer.post("/api/v1/jobs", json=job_payload(**overrides))
    assert response.status_code == 201, response.text
    return response.json()
