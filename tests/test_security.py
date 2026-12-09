
from security.security_scanner import analyze_security


def test_detects_hardcoded_secret():
    diff = """diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1,1 +1,2 @@
+API_KEY = "example_secret_value_12345"
"""
    result = analyze_security(diff)

    assert result["total_findings"] >= 1
    assert result["risk_level"] == "critical"


def test_detects_unsafe_eval():
    diff = """diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1,1 +1,2 @@
+result = eval(user_input)
"""
    result = analyze_security(diff)

    assert result["total_findings"] >= 1
    assert result["risk_level"] == "high"


def test_ignores_removed_vulnerable_code():
    diff = """diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1,2 +1,1 @@
-result = eval(user_input)
+result = safe_function(user_input)
"""
    result = analyze_security(diff)

    assert result["total_findings"] == 0
    assert result["risk_level"] == "low"


def test_clean_diff_has_low_risk():
    diff = """diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1,1 +1,2 @@
+def greet():
+    return "Hello"
"""
    result = analyze_security(diff)

    assert result["total_findings"] == 0
    assert result["risk_level"] == "low"
