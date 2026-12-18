from tests.helpers import DEFAULT_PROFILE, make_candidate, register

URL = "/api/v1/candidates/me"


def test_profile_lifecycle(client):
    account = register(client, "candidate")
    assert account.get(URL).status_code == 404
    assert account.get(URL).json()["error"]["code"] == "profile_required"

    created = account.put(URL, json=DEFAULT_PROFILE)
    assert created.status_code == 200
    body = created.json()
    assert body["full_name"] == "Asha Verma"
    assert [s["name"] for s in body["skills"]] == ["JavaScript", "Python", "React", "SQL"]

    patched = account.patch(URL, json={"total_experience_years": 3.5, "job_type_pref": "either"})
    assert patched.json()["total_experience_years"] == 3.5
    assert len(patched.json()["skills"]) == 4  # untouched

    assert account.delete(URL).status_code == 204
    assert account.get(URL).status_code == 404


def test_put_replaces_skills_and_locations(client):
    account = make_candidate(client)
    profile = {**DEFAULT_PROFILE, "skills": [{"name": "go", "years": 2.5}], "location_ids": [1, 2]}
    body = account.put(URL, json=profile).json()
    assert [(s["name"], s["years"]) for s in body["skills"]] == [("Go", 2.5)]
    assert len(body["locations"]) == 2


def test_patch_skills_and_locations(client):
    account = make_candidate(client)
    body = account.patch(URL, json={"skills": [{"name": "Docker"}], "location_ids": [3]}).json()
    assert [s["name"] for s in body["skills"]] == ["Docker"]
    assert len(body["locations"]) == 1
    cleared = account.patch(URL, json={"location_ids": []}).json()
    assert cleared["locations"] == []


def test_patch_without_profile_is_404(client):
    assert (
        register(client, "candidate").patch(URL, json={"full_name": "Sam Lee"}).status_code == 404
    )


def test_validation_errors(client):
    account = register(client, "candidate")
    cases = {
        "unknown skill": {**DEFAULT_PROFILE, "skills": [{"name": "Underwater Basket Weaving"}]},
        "unknown location": {**DEFAULT_PROFILE, "location_ids": [999999]},
        "duplicate skill": {**DEFAULT_PROFILE, "skills": [{"name": "Python"}, {"name": "python"}]},
        "negative experience": {**DEFAULT_PROFILE, "total_experience_years": -1},
        "huge experience": {**DEFAULT_PROFILE, "total_experience_years": 99},
        "bad type": {**DEFAULT_PROFILE, "job_type_pref": "freelance"},
        "digits in name": {**DEFAULT_PROFILE, "full_name": "R2D2"},
        "empty name": {**DEFAULT_PROFILE, "full_name": " "},
        "long name": {**DEFAULT_PROFILE, "full_name": "A" * 101},
        "too many skills": {**DEFAULT_PROFILE, "skills": [{"name": f"S{i}"} for i in range(51)]},
        "unknown field": {**DEFAULT_PROFILE, "user_id": 1},
        "bad years": {**DEFAULT_PROFILE, "skills": [{"name": "Python", "years": -2}]},
    }
    for label, body in cases.items():
        response = account.put(URL, json=body)
        assert response.status_code == 422, label


def test_error_does_not_echo_the_input(client):
    account = register(client, "candidate")
    payload = "<script>alert(1)</script>"
    response = account.put(URL, json={**DEFAULT_PROFILE, "full_name": payload})
    assert response.status_code == 422
    assert payload not in response.text


def test_employer_cannot_use_candidate_endpoints(client):
    employer = register(client, "employer")
    for call in (employer.get, employer.delete):
        assert call(URL).status_code == 403
    assert employer.put(URL, json=DEFAULT_PROFILE).status_code == 403


def test_anonymous_cannot_use_candidate_endpoints(client):
    assert client.get(URL).status_code == 401
    assert client.put(URL, json=DEFAULT_PROFILE).status_code == 401
