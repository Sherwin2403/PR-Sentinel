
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


def test_file_names_with_spaces_lose_gits_trailing_tab():
    # git writes "+++ b/README (1).md<TAB>" when a file name contains a space
    diff = (
        "diff --git a/README (1).md b/README (1).md\n"
        "new file mode 100644\n"
        "--- /dev/null\t\n"
        "+++ b/README (1).md\t\n"
        "@@ -0,0 +1 @@\n"
        "+# Title\n"
    )
    assert analyze_diff(diff)["files"][0]["file"] == "README (1).md"


def test_plain_diff_timestamps_are_not_part_of_the_name():
    diff = (
        "--- report.py\t2026-01-01 10:00:00.000000000 +0000\n"
        "+++ report.py\t2026-01-02 10:00:00.000000000 +0000\n"
        "@@ -1 +1 @@\n"
        "-a = 1\n"
        "+a = 2\n"
    )
    assert analyze_diff(diff)["files"][0]["file"] == "report.py"
