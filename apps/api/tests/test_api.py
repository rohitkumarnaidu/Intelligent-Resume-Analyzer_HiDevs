"""Contract tests for the FastAPI backend (offline/deterministic path)."""

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from apps.api.server import create_app
from resume_analyzer.config import get_settings

RESUME_TEXT = (
    "Priya Nair\nEmail: priya@example.com\n"
    "Software Engineer with 3 years of experience.\n"
    "Technical Skills: Python, FastAPI, Docker\n"
    "Education: B.Tech in Computer Science\n"
)

INLINE_JOB = {
    "title": "AI Engineer",
    "skills": "Python, FastAPI, Kubernetes",
    "min_experience": "2",
    "required_education": "B.Tech",
    "use_llm": "false",
}


@pytest.fixture()
def client():
    return TestClient(create_app())


def test_health_and_ready(client):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}

    ready = client.get("/ready")
    assert ready.status_code == 200
    body = ready.json()
    assert body["status"] == "ready"
    assert body["fallback_available"] is True
    assert isinstance(body["llm_configured"], bool)


def test_job_create_list_and_get(client):
    created = client.post(
        "/jobs",
        json={
            "title": "AI Engineer",
            "required_skills": ["Python", "FastAPI"],
            "min_experience": 2.0,
            "required_education": "B.Tech",
        },
    )
    assert created.status_code == 201
    job = created.json()
    assert job["id"]
    assert job["title"] == "AI Engineer"

    listed = client.get("/jobs")
    assert listed.status_code == 200
    assert [j["id"] for j in listed.json()] == [job["id"]]

    fetched = client.get(f"/jobs/{job['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["id"] == job["id"]


def test_get_missing_job_returns_typed_404(client):
    response = client.get("/jobs/does-not-exist")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "job_not_found"


def test_job_validation_error(client):
    response = client.post("/jobs", json={"title": "", "required_skills": []})
    assert response.status_code == 422


def test_analyze_text_with_inline_job_offline(client):
    response = client.post("/analyze", data={**INLINE_JOB, "text": RESUME_TEXT})
    assert response.status_code == 201
    assert response.headers.get("X-Correlation-ID")

    body = response.json()
    assert body["id"]
    assert body["candidate"]["name"] == "Priya Nair"
    assert body["candidate"]["model"] == "deterministic-fallback"
    assert body["source"] == "fallback"
    assert body["model"] == "deterministic-fallback"
    assert body["prompt_version"] == "fallback-v1"
    assert body["matched_skills"] == ["Python", "FastAPI"]
    assert body["missing_skills"] == ["Kubernetes"]

    fetched = client.get(f"/analyses/{body['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["id"] == body["id"]


def test_analyze_with_stored_job(client):
    created = client.post(
        "/jobs",
        json={"title": "Backend Dev", "required_skills": ["Python"], "min_experience": 1.0},
    )
    job_id = created.json()["id"]

    response = client.post(
        "/analyze", data={"text": RESUME_TEXT, "job_id": job_id, "use_llm": "false"}
    )
    assert response.status_code == 201
    assert response.json()["job_title"] == "Backend Dev"


def test_analyze_errors_are_typed(client):
    no_resume = client.post("/analyze", data={**INLINE_JOB})
    assert no_resume.status_code == 422
    assert no_resume.json()["error"]["code"] == "resume_required"

    no_job = client.post("/analyze", data={"text": RESUME_TEXT, "use_llm": "false"})
    assert no_job.status_code == 422
    assert no_job.json()["error"]["code"] == "job_required"

    unknown_job = client.post(
        "/analyze", data={"text": RESUME_TEXT, "job_id": "missing", "use_llm": "false"}
    )
    assert unknown_job.status_code == 404
    assert unknown_job.json()["error"]["code"] == "job_not_found"


def test_candidate_endpoints_require_persistence(client):
    response = client.get("/candidates/some-id")
    assert response.status_code == 501
    assert response.json()["error"]["code"] == "persistence_not_configured"


def test_db_backed_flow_dedupe_and_hard_delete(tmp_path):
    settings = replace(
        get_settings(), database_url=f"sqlite:///{tmp_path / 'api.db'}"
    )
    db_client = TestClient(create_app(settings))

    created = db_client.post(
        "/jobs",
        json={"title": "AI Engineer", "required_skills": ["Python"], "min_experience": 1.0},
    )
    assert created.status_code == 201
    job_id = created.json()["id"]

    first = db_client.post(
        "/analyze", data={"text": RESUME_TEXT, "job_id": job_id, "use_llm": "false"}
    )
    assert first.status_code == 201
    candidate_id = first.json()["candidate"]["id"]
    analysis_id = first.json()["id"]
    assert candidate_id

    second = db_client.post(
        "/analyze", data={"text": RESUME_TEXT, "job_id": job_id, "use_llm": "false"}
    )
    assert second.status_code == 201
    assert second.json()["candidate"]["id"] == candidate_id

    fetched = db_client.get(f"/candidates/{candidate_id}")
    assert fetched.status_code == 200
    assert fetched.json()["email"] == "priya@example.com"
    assert fetched.json()["created_at"]

    deleted = db_client.delete(f"/candidates/{candidate_id}")
    assert deleted.status_code == 204

    gone = db_client.get(f"/candidates/{candidate_id}")
    assert gone.status_code == 404
    assert gone.json()["error"]["code"] == "candidate_not_found"

    orphaned = db_client.get(f"/analyses/{analysis_id}")
    assert orphaned.status_code == 404


def test_analyze_unsupported_file_returns_typed_422(client):
    response = client.post(
        "/analyze",
        data=INLINE_JOB,
        files={"file": ("resume.exe", b"data", "application/octet-stream")},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "file_load_error"


def _make_db_client(tmp_path):
    settings = replace(get_settings(), database_url=f"sqlite:///{tmp_path / 'api.db'}")
    return TestClient(create_app(settings))


def test_batch_of_twenty_completes_ranked(tmp_path):
    import time

    db_client = _make_db_client(tmp_path)
    files = []
    for i in range(20):
        skills = "Python, Docker" if i % 2 == 0 else "Python"
        text = (
            f"Candidate {i}\nc{i}@example.com\n"
            f"Engineer with {i * 0.5} years of experience.\n"
            f"Technical Skills: {skills}\nEducation: B.Tech\n"
        )
        files.append(("files", (f"c{i}.txt", text.encode(), "text/plain")))

    created = db_client.post(
        "/batch",
        data={
            "title": "AI Engineer",
            "skills": "Python, Docker, Kubernetes",
            "min_experience": "5",
            "required_education": "B.Tech",
            "use_llm": "false",
        },
        files=files,
    )
    assert created.status_code == 202
    batch_id = created.json()["id"]

    body = None
    for _ in range(100):
        fetched = db_client.get(f"/batch/{batch_id}")
        assert fetched.status_code == 200
        body = fetched.json()
        if body["status"] in ("completed", "partial", "failed"):
            break
        time.sleep(0.1)

    assert body["status"] == "completed"
    assert body["total_count"] == 20
    assert body["completed_count"] == 20
    assert body["failed_count"] == 0
    assert len(body["items"]) == 20
    scores = [r["total_score"] for r in body["results"]]
    assert len(scores) == 20
    assert scores == sorted(scores, reverse=True)


def test_batch_requires_persistence(client):
    response = client.post(
        "/batch",
        data={"title": "AI Engineer", "skills": "Python", "use_llm": "false"},
        files={"files": ("r.txt", RESUME_TEXT.encode(), "text/plain")},
    )
    assert response.status_code == 501
    assert response.json()["error"]["code"] == "persistence_not_configured"


def test_analyses_list_filters_pagination_and_export(tmp_path):
    db_client = _make_db_client(tmp_path)
    job = {
        "title": "Backend Engineer",
        "skills": "Python, Docker",
        "min_experience": "1",
        "required_education": "B.Tech",
        "use_llm": "false",
    }
    texts = [
        "Candidate A\na@example.com\nEngineer with 5 years of experience.\n"
        "Technical Skills: Python, Docker\nEducation: B.Tech\n",
        "Candidate B\nb@example.com\nEngineer with 1 years of experience.\n"
        "Technical Skills: SQL\nEducation: B.Tech\n",
        "Candidate C\nc@example.com\nEngineer with 0.5 years of experience.\n"
        "Technical Skills: Python, Docker\nEducation: B.Tech\n",
    ]
    for text in texts:
        created = db_client.post("/analyze", data={**job, "text": text})
        assert created.status_code == 201

    strong = db_client.get("/analyses", params={"min_score": 60})
    assert strong.status_code == 200
    assert strong.json()["total"] == 2

    searched = db_client.get("/analyses", params={"q": "candidate a"})
    assert searched.status_code == 200
    assert searched.json()["total"] == 1
    assert searched.json()["items"][0]["candidate"]["name"] == "Candidate A"

    paged = db_client.get("/analyses", params={"page": 2, "page_size": 2})
    assert paged.status_code == 200
    assert paged.json()["total"] == 3
    assert len(paged.json()["items"]) == 1

    exported = db_client.get("/analyses/export")
    assert exported.status_code == 200
    assert exported.headers["content-type"].startswith("text/csv")
    lines = exported.text.strip().splitlines()
    assert lines[0].startswith("candidate,email,job,score")
    assert len(lines) == 4


def test_result_cache_hit_returns_same_analysis(tmp_path):
    db_client = _make_db_client(tmp_path)
    payload = {**INLINE_JOB, "text": RESUME_TEXT}

    first = db_client.post("/analyze", data=payload)
    second = db_client.post("/analyze", data=payload)

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["estimated_tokens"] > 0
    assert second.json()["id"] == first.json()["id"]


def _auth_client(**overrides):
    merged = {"api_keys": {"recruit-key": "recruiter", "admin-key": "admin"}, **overrides}
    settings = replace(get_settings(), **merged)
    return TestClient(create_app(settings))


def test_auth_required_and_roles_enforced():
    auth_client = _auth_client()

    missing = auth_client.get("/jobs")
    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "authentication_required"

    bad_key = auth_client.get("/jobs", headers={"X-API-Key": "wrong"})
    assert bad_key.status_code == 401

    recruiter = auth_client.get("/jobs", headers={"X-API-Key": "recruit-key"})
    assert recruiter.status_code == 200

    forbidden = auth_client.delete(
        "/candidates/some-id", headers={"X-API-Key": "recruit-key"}
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "forbidden"

    # Admin passes the role gate (then hits the no-database 501 in memory mode).
    admin_delete = auth_client.delete(
        "/candidates/some-id", headers={"X-API-Key": "admin-key"}
    )
    assert admin_delete.status_code == 501


def test_jwt_bearer_auth_flow():
    import jwt as pyjwt

    jwt_client = _auth_client(jwt_secret="test-secret")

    def token_for(role, secret="test-secret", **extra):
        claims = {"sub": "user-1", "role": role, **extra}
        return pyjwt.encode(claims, secret, algorithm="HS256")

    ok = jwt_client.get(
        "/jobs", headers={"Authorization": f"Bearer {token_for('recruiter')}"}
    )
    assert ok.status_code == 200

    bad_secret = jwt_client.get(
        "/jobs",
        headers={"Authorization": f"Bearer {token_for('recruiter', secret='wrong')}"},
    )
    assert bad_secret.status_code == 401
    assert bad_secret.json()["error"]["code"] == "authentication_required"

    expired = jwt_client.get(
        "/jobs",
        headers={"Authorization": f"Bearer {token_for('admin', exp=1)}"},
    )
    assert expired.status_code == 401

    viewer = jwt_client.get(
        "/jobs", headers={"Authorization": f"Bearer {token_for('viewer')}"}
    )
    assert viewer.status_code == 403

    admin_delete = jwt_client.delete(
        "/candidates/some-id",
        headers={"Authorization": f"Bearer {token_for('admin')}"},
    )
    assert admin_delete.status_code == 501  # passed admin gate; no DB in memory mode


def test_production_requires_api_keys():
    settings = replace(get_settings(), api_env="production", api_keys={})
    try:
        create_app(settings)
    except RuntimeError as exc:
        assert "API_KEYS" in str(exc)
    else:
        raise AssertionError("create_app should reject production without API keys")


def test_rate_limit_returns_429():
    limited = _auth_client(api_keys={}, rate_limit_per_minute=2)
    assert limited.get("/jobs").status_code == 200
    assert limited.get("/jobs").status_code == 200
    third = limited.get("/jobs")
    assert third.status_code == 429
    assert third.json()["error"]["code"] == "rate_limited"
    assert third.headers.get("Retry-After") == "60"
    # Health checks stay exempt for platform probes.
    assert limited.get("/health").status_code == 200


def test_cors_preflight_when_configured():
    cors_client = _auth_client(api_keys={}, cors_origins=["http://localhost:3000"])
    response = cors_client.options(
        "/jobs",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"
