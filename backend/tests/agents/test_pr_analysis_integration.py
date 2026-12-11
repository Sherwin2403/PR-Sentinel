
from contextlib import contextmanager
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


SAMPLE_DIFF = """diff --git a/pricing.py b/pricing.py
--- a/pricing.py
+++ b/pricing.py
@@ -1,2 +1,3 @@
 def calculate_discount(price, discount):
+    print("Updated discount calculation")
     return price - (price * discount / 100)
"""


def sample_dependency_result():
    return {
        "diff_analysis": {},
        "change_analysis": {
            "changed_function_count": 1,
            "changed_functions": [
                {
                    "function": "pricing.calculate_discount",
                    "file": "pricing.py",
                    "start_line": 1,
                    "end_line": 3,
                    "changed_lines": [2],
                }
            ],
            "analyzed_files": ["pricing.py"],
        },
        "dependency_analysis": {
            "total_nodes": 4,
            "total_dependencies": 2,
            "analysis": [
                {
                    "changed_function": "pricing.calculate_discount",
                    "found": True,
                    "affected_functions": ["checkout.checkout"],
                    "impact_count": 1,
                }
            ],
        },
    }


def make_payload(diff=SAMPLE_DIFF):
    return {
        "repository": "Sherwin2403/PR-Sentinel",
        "pr_number": 1,
        "title": "Update discount calculation",
        "description": "Test dependency integration",
        "base_branch": "main",
        "head_branch": "feature/test",
        "diff": diff,
    }


@contextmanager
def mock_pr_source():
    with patch(
        "app.services.review_service.fetch_pr_source"
    ) as mocked_fetch:
        mocked_fetch.return_value.__enter__.return_value = "/tmp/fake-pr"
        yield mocked_fetch


def test_dependency_analysis_success():
    with mock_pr_source() as mocked_fetch:
        with patch(
            "app.services.review_service.analyze_pr_dependencies",
            return_value=sample_dependency_result(),
        ):
            with patch(
                "app.services.review_service.review_code",
                return_value={},
            ):
                response = client.post(
                    "/api/v1/pull-request/analyze",
                    json=make_payload(),
                )

    assert response.status_code == 202

    dependency = response.json()["dependency_analysis"]

    assert dependency["status"] == "completed"
    assert dependency["change_analysis"]["changed_function_count"] == 1
    assert dependency["total_nodes"] == 4
    assert dependency["analysis"][0]["impact_count"] == 1
    mocked_fetch.assert_called_once()


def test_dependency_analysis_unavailable():
    with patch(
        "app.services.review_service.fetch_pr_source",
        side_effect=RuntimeError("GitHub unavailable"),
    ):
        with patch(
            "app.services.review_service.review_code",
            return_value={},
        ):
            response = client.post(
                "/api/v1/pull-request/analyze",
                json=make_payload(),
            )

    assert response.status_code == 202

    dependency = response.json()["dependency_analysis"]

    assert dependency["status"] == "unavailable"
    assert dependency["analysis"] == []


def test_dependency_analysis_skipped_without_python_changes():
    diff = """diff --git a/README.md b/README.md
--- a/README.md
+++ b/README.md
@@ -1 +1,2 @@
 Project documentation
+Updated documentation
"""

    with patch(
        "app.services.review_service.fetch_pr_source"
    ) as mocked_fetch:
        with patch(
            "app.services.review_service.review_code",
            return_value={},
        ):
            response = client.post(
                "/api/v1/pull-request/analyze",
                json=make_payload(diff),
            )

    assert response.status_code == 202

    dependency = response.json()["dependency_analysis"]

    assert dependency["status"] == "skipped"
    assert dependency["analysis"] == []
    mocked_fetch.assert_not_called()
