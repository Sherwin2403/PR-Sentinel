"""Tests for the PR Sentinel AI engine. The LLM is faked, so these run without Ollama."""

import json
from pathlib import Path

import pytest

from ai_engine import model, reviewer
from ai_engine.diff_parser import diff_stats, parse_diff
from ai_engine.static_checks import run_static_checks

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def sample(name: str) -> str:
    return (SAMPLES / name).read_text(encoding="utf-8")


def rules(diff: str) -> set[tuple[int, str]]:
    return {(i.line, i.rule) for i in run_static_checks(parse_diff(diff))}


def py_diff(code: str, path: str = "m.py") -> str:
    lines = code.strip("\n").splitlines()
    body = "\n".join("+" + l for l in lines)
    return f"diff --git a/{path} b/{path}\n--- /dev/null\n+++ b/{path}\n@@ -0,0 +1,{len(lines)} @@\n{body}\n"


# ---------------------------------------------------------------- diff parsing

def test_parse_new_file_and_line_numbers():
    files = parse_diff(sample("zero_division.diff"))
    assert len(files) == 1
    f = files[0]
    assert f.path == "calculator.py" and f.is_new and f.language == "python"
    assert [(l.new_lineno, l.content) for l in f.added_lines] == [
        (1, "def divide(a, b):"), (2, "    return a / b"),
    ]


def test_parse_hunk_in_middle_of_file():
    f = parse_diff(sample("average_in_existing_file.diff"))[0]
    assert not f.is_new
    assert [l.new_lineno for l in f.added_lines] == [11, 12, 13, 14]
    stats = diff_stats([f])
    assert stats["lines_added"] == 4 and stats["lines_removed"] == 0


def test_stats_flag_sensitive_files():
    stats = diff_stats(parse_diff(sample("security_issues.diff")))
    assert stats["files"][0]["sensitive"] is True


# ------------------------------------------------------------- static checks

@pytest.mark.parametrize("code", [
    "def divide(a, b):\n    return a / b",
    "def f(a, b):\n    return a // b",
    "def f(a, b):\n    return a % b",
    "def avg(xs):\n    return sum(xs) / len(xs)",
    "def f(total, n):\n    total /= n\n    return total",
])
def test_unguarded_division_is_flagged(code):
    assert any(r == "unguarded-division" for _, r in rules(py_diff(code)))


@pytest.mark.parametrize("code", [
    "def divide(a, b):\n    if b == 0:\n        raise ValueError()\n    return a / b",
    "def divide(a, b):\n    if not b:\n        return 0\n    return a / b",
    "def avg(xs):\n    return sum(xs) / len(xs) if xs else 0",
    "def f(a, b):\n    try:\n        return a / b\n    except ZeroDivisionError:\n        return None",
    "def half(x):\n    return x / 2",
    'def fmt(name):\n    return "hello %s" % name',
])
def test_guarded_or_safe_division_is_not_flagged(code):
    assert not any(r == "unguarded-division" for _, r in rules(py_diff(code)))


def test_division_by_literal_zero():
    assert (2, "division-by-literal-zero") in rules(py_diff("def f(x):\n    return x / 0"))


def test_division_in_partial_hunk_that_does_not_parse():
    # Only the middle of a method is visible; AST parse of the hunk alone may fail.
    assert (13, "unguarded-division") in rules(sample("average_in_existing_file.diff"))


def test_security_rules():
    found = rules(sample("security_issues.diff"))
    assert (4, "hardcoded-secret") in found
    assert (9, "sql-injection") in found
    assert (14, "shell-injection") in found


def test_javascript_division_and_secret():
    diff = (
        "diff --git a/src/a.js b/src/a.js\n--- a/src/a.js\n+++ b/src/a.js\n"
        "@@ -1,1 +1,3 @@\n const x = 1;\n+const ratio = hits / total;\n"
        '+const apiKey = "sk-live-1234567890";\n'
    )
    found = rules(diff)
    assert (2, "unguarded-division") in found
    assert (3, "hardcoded-secret") in found


def test_clean_change_has_no_static_findings():
    assert rules(sample("clean_change.diff")) == set()


# ---------------------------------------------------------- full pipeline

class FakeModel:
    """Stands in for Ollama: returns canned JSON for the review and summary prompts."""

    def __init__(self, issues=None, summary="Adds a divide function.", fail=None):
        self.issues = issues or []
        self.summary = summary
        self.fail = fail

    def __call__(self, prompt, schema=None, seed=42, max_tokens=0):
        if self.fail:
            raise self.fail
        props = (schema or {}).get("properties", {})
        if "issues" not in props:          # the separate summary call (multi-part diffs)
            return json.dumps({"change_summary": self.summary})
        return json.dumps({"analysis": "checked each line", "issues": self.issues,
                           "change_summary": self.summary})


@pytest.fixture
def fake(monkeypatch):
    def install(**kw):
        fm = FakeModel(**kw)
        monkeypatch.setattr(model, "generate_response", fm)
        return fm
    return install


def test_zero_division_found_even_if_ai_misses_it(fake):
    fake(issues=[])  # the small model says "no issues"
    result = reviewer.review_code(sample("zero_division.diff"))
    assert result["risk_level"] == "high"
    assert result["issues"][0]["line"] == 2
    assert result["issues"][0]["source"] == "static"
    assert result["ai"]["status"] == "ok"
    assert "divide" in result["summary"]


def test_ai_and_static_agreement_is_merged(fake):
    fake(issues=[{
        "file": "calculator.py", "line": 2, "category": "bug", "severity": "high",
        "description": "b may be zero, raising ZeroDivisionError", "suggestion": "check b",
    }])
    result = reviewer.review_code(sample("zero_division.diff"))
    assert len(result["issues"]) == 1
    assert result["issues"][0]["source"] == "static+ai"


def test_hallucinated_ai_findings_are_dropped(fake):
    fake(issues=[
        # claims division by zero on a line with no division
        {"file": "utils/text.py", "line": 6, "category": "bug", "severity": "high",
         "description": "May raise ZeroDivisionError", "suggestion": "check"},
        # points at a line that was not changed
        {"file": "utils/text.py", "line": 1, "category": "bug", "severity": "high",
         "description": "slugify is wrong", "suggestion": "fix"},
    ])
    result = reviewer.review_code(sample("clean_change.diff"))
    assert result["issues"] == []
    assert result["risk_level"] == "low"


@pytest.mark.parametrize("model_tag, expected", [
    ("qwen2.5-coder:1.5b-instruct", "medium"),  # small model: AI-only findings capped
    ("qwen2.5-coder:14b", "critical"),           # 7B+: the model's severity is trusted
])
def test_ai_only_findings_capped_only_for_small_models(fake, monkeypatch, model_tag, expected):
    monkeypatch.delenv("PR_SENTINEL_TRUST_AI", raising=False)
    monkeypatch.setattr(model, "_active_model", model_tag)
    fake(issues=[{
        "file": "utils/text.py", "line": 6, "category": "bug", "severity": "critical",
        "description": "text may be None, so .split() raises AttributeError",
        "suggestion": "handle None",
    }])
    result = reviewer.review_code(sample("clean_change.diff"))
    assert len(result["issues"]) == 1
    assert result["issues"][0]["source"] == "ai"
    assert result["issues"][0]["severity"] == expected
    assert result["ai"]["model"] == model_tag


def test_review_survives_ollama_being_down(fake):
    fake(fail=ConnectionError("Failed to connect to Ollama"))
    result = reviewer.review_code(sample("zero_division.diff"))
    assert result["ai"]["status"] == "unavailable"
    assert result["issues"][0]["rule"] == "unguarded-division"


def test_review_survives_invalid_json(fake, monkeypatch):
    monkeypatch.setattr(model, "generate_response", lambda *a, **k: "not json")
    result = reviewer.review_code(sample("zero_division.diff"))
    assert result["ai"]["status"] == "invalid_output"
    assert len(result["issues"]) == 1


def test_no_ai_mode_and_plain_code_input():
    result = reviewer.review_code("def avg(xs):\n    return sum(xs) / len(xs)\n", use_ai=False)
    assert result["ai"]["status"] == "skipped"
    assert result["issues"][0]["file"] == "snippet.py"


def test_empty_diff_rejected():
    with pytest.raises(ValueError):
        reviewer.review_code("   ")
