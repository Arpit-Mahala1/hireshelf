from app.data.skills import SKILLS
from tests.helpers import register

API = "/api/v1"


def test_skills_list_is_available_to_signed_in_users(client):
    user = register(client, "candidate")
    skills = user.get(f"{API}/skills").json()
    assert len(skills) > 300
    assert skills == sorted(skills, key=lambda s: s["name"])
    assert {"id", "name", "category"} == set(skills[0])
    assert client.get(f"{API}/skills").status_code == 401


def test_skill_search_is_case_insensitive(client):
    user = register(client, "employer")
    names = [s["name"] for s in user.get(f"{API}/skills", params={"q": "pyth"}).json()]
    assert "Python" in names
    assert user.get(f"{API}/skills", params={"q": "z" * 61}).status_code == 422


def test_location_search(client):
    user = register(client, "candidate")
    found = user.get(f"{API}/locations", params={"q": "berl"}).json()
    assert [loc["label"] for loc in found] == ["Berlin, Berlin"]
    assert len(user.get(f"{API}/locations", params={"limit": 5}).json()) == 5
    assert user.get(f"{API}/locations", params={"limit": 101}).status_code == 422


def test_error_shape_for_unknown_routes_and_methods(client):
    missing = client.get("/api/v1/nope")
    assert missing.status_code == 404
    assert missing.json() == {"error": {"code": "not_found", "message": "That does not exist."}}
    wrong_method = client.put("/health")
    assert wrong_method.status_code == 405


def test_the_whole_catalog_is_returned_with_categories(client):
    user = register(client, "candidate")
    skills = user.get(f"{API}/skills").json()
    assert len(skills) == len(SKILLS)
    by_name = {s["name"]: s["category"] for s in skills}
    assert by_name["COBOL"] == "Programming languages"
    assert by_name["Hindi"] == "Spoken languages"
    assert by_name["Nursing"] == "Healthcare"
