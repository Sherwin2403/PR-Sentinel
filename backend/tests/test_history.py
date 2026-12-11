import pytest
from fastapi.testclient import TestClient

from ai_engine.reviewer import review_code
from app.main import app
from app.services import history_service, review_service

client = TestClient(app)


@pytest.fixture(autouse=True)
def rules_only(monkeypatch):
    # These tests are about history, not the review: skip the AI model so they run fast.
    monkeypatch.setattr(review_service, "review_code", lambda diff: review_code(diff, use_ai=False))


def payload(pr_number=1, title="Add ratio helper"):
    return {
        "repository": "team/pr-sentinel",
        "pr_number": pr_number,
        "title": title,
        "base_branch": "main",
        "head_branch": "feature/ratio",
        "diff": (
            # JavaScript, so the dependency check (Python only, downloads from GitHub) is skipped
            "diff --git a/calc.js b/calc.js\n--- a/calc.js\n+++ b/calc.js\n"
            "@@ -1 +1,3 @@\n const x = 1;\n+function ratio(a, b) {\n+  return a / b; }\n"
        ),
    }


def analyze(**kw):
    response = client.post("/api/v1/pull-request/analyze", json=payload(**kw))
    assert response.status_code == 202
    return response.json()


def test_each_analysis_is_saved_and_can_be_reopened():
    report = analyze()
    assert report["analysis_id"] is not None

    listing = client.get("/api/v1/history").json()
    assert listing["total"] == 1
    item = listing["items"][0]
    assert item["id"] == report["analysis_id"]
    assert item["title"] == "Add ratio helper"
    assert item["risk_level"] == report["ai_review"]["risk_level"]
    assert item["issue_count"] == len(report["ai_review"]["issues"])
    assert "result_json" not in item          # the list stays small

    entry = client.get(f"/api/v1/history/{report['analysis_id']}").json()
    assert entry["request"]["diff"] == payload()["diff"]
    assert entry["result"]["ai_review"]["issues"] == report["ai_review"]["issues"]


def test_history_is_newest_first_and_paged():
    for n in (1, 2, 3):
        analyze(pr_number=n, title=f"PR {n}")
    page = client.get("/api/v1/history", params={"limit": 2}).json()
    assert page["total"] == 3
    assert [i["title"] for i in page["items"]] == ["PR 3", "PR 2"]
    rest = client.get("/api/v1/history", params={"limit": 2, "offset": 2}).json()
    assert [i["title"] for i in rest["items"]] == ["PR 1"]


def test_delete_one_and_clear_all():
    first = analyze(pr_number=1)["analysis_id"]
    analyze(pr_number=2)

    assert client.delete(f"/api/v1/history/{first}").status_code == 204
    assert client.get(f"/api/v1/history/{first}").status_code == 404
    assert client.delete(f"/api/v1/history/{first}").status_code == 404

    assert client.delete("/api/v1/history").json() == {"deleted": 1}
    assert client.get("/api/v1/history").json() == {"total": 0, "items": []}


def test_only_the_newest_reports_are_kept(monkeypatch):
    monkeypatch.setenv("PR_SENTINEL_HISTORY_LIMIT", "2")
    for n in (1, 2, 3):
        analyze(pr_number=n, title=f"PR {n}")
    assert [i["title"] for i in client.get("/api/v1/history").json()["items"]] == ["PR 3", "PR 2"]


def test_a_history_failure_does_not_fail_the_analysis(monkeypatch, tmp_path):
    # Point the database at a folder: SQLite can't open it, the analysis still succeeds.
    monkeypatch.setenv("PR_SENTINEL_HISTORY_DB", str(tmp_path))
    report = analyze()
    assert report["analysis_id"] is None and report["status"] == "completed"


def test_save_analysis_handles_missing_fields():
    assert history_service.save_analysis({"repository": "a/b", "pr_number": 1, "title": "t"}, {}) is not None
