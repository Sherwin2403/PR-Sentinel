
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_home_endpoint():
    response = client.get("/")

    assert response.status_code == 200
    assert response.json()["status"] == "Backend is running"


def test_health_endpoint():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_pull_request_submission():
    payload = {
        "repository": "Sherwin2403/PR-Sentinel",
        "pr_number": 1,
        "title": "Add login validation",
        "description": "Improves login validation",
        "base_branch": "main",
        "head_branch": "feature/login-validation",
        "diff": "def login(username):\n    return username"
    }

    response = client.post(
        "/api/v1/pull-request/analyze",
        json=payload
    )

    assert response.status_code == 202
    assert response.json()["repository"] == payload["repository"]
    assert response.json()["pr_number"] == 1


def test_invalid_pull_request():
    payload = {
        "repository": "Sherwin2403/PR-Sentinel",
        "pr_number": -1,
        "title": "Invalid PR",
        "base_branch": "main",
        "head_branch": "feature/test",
        "diff": "print('hello')"
    }

    response = client.post(
        "/api/v1/pull-request/analyze",
        json=payload
    )

    assert response.status_code == 422
