
from app.services.diff_service import analyze_diff


def test_analyze_diff():
    diff = """diff --git a/app.py b/app.py
index 1234567..abcdefg 100644
--- a/app.py
+++ b/app.py
@@ -1,2 +1,3 @@
 print("Hello")
+print("New feature")
-print("Old feature")
"""

    result = analyze_diff(diff)

    assert result["changed_files"] == 1
    assert result["total_additions"] == 1
    assert result["total_deletions"] == 1
    assert result["files"][0]["file"] == "app.py"


def test_analyze_empty_diff():
    result = analyze_diff("")

    assert result["changed_files"] == 0
    assert result["total_additions"] == 0
    assert result["total_deletions"] == 0
    assert result["files"] == []


def test_analyze_multiple_files():
    diff = """diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
+print("Hello")
diff --git a/utils.py b/utils.py
--- a/utils.py
+++ b/utils.py
+print("Utility")
-print("Old utility")
"""

    result = analyze_diff(diff)

    assert result["changed_files"] == 2
    assert result["total_additions"] == 2
    assert result["total_deletions"] == 1
