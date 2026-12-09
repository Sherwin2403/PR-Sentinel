"""PR Sentinel review pipeline.

    diff text
      -> parse_diff          (which lines changed, how much)
      -> run_static_checks   (deterministic safety net for known bug classes)
      -> LLM review          (explanation + issues no rule covers)
      -> merge + ground      (drop AI findings that don't point at changed code)
      -> score_risk          (deterministic 0-100 score with reasons)

If Ollama is down or returns garbage, the review still completes with the
static findings, and ``result["ai"]["status"]`` says what happened.
"""

from __future__ import annotations

import ast
import os
import re
import time

from pydantic import ValidationError

from . import model
from .diff_parser import DiffLine, FileDiff, Hunk, diff_stats, parse_diff
from .prompts import build_review_prompt, build_summary_prompt
from .risk import SEVERITY_RANK, score_risk
from .schemas import AIStatus, Issue, LLMReview, LLMSummary, ReviewResult
from .static_checks import run_static_checks

AI_ATTEMPTS = 2


def _as_new_file(code: str) -> list[FileDiff]:
    """Accept plain source code (not a diff) by treating it as a new file."""
    try:
        ast.parse(code)
        name = "snippet.py"
    except SyntaxError:
        name = "snippet.txt"
    lines = [DiffLine("added", text, i) for i, text in enumerate(code.splitlines(), start=1)]
    return [FileDiff(path=name, is_new=True, hunks=[Hunk(new_start=1, lines=lines)])]


# Small models sometimes report a bug type on a line that can't have it
# (e.g. "ZeroDivisionError" on a line with no division). If the claim names
# one of these bug types, the flagged line must contain the matching code.
CLAIM_EVIDENCE = [
    (re.compile(r"zero|divi", re.I), re.compile(r"/|%|\bdiv", re.I)),
    (re.compile(r"\bsql\b", re.I), re.compile(r"select|insert|update|delete|execute|query|cursor", re.I)),
    (re.compile(r"command injection|shell", re.I), re.compile(r"system|popen|subprocess|exec|spawn|shell", re.I)),
    (re.compile(r"\beval\b|\bexec\b", re.I), re.compile(r"eval|exec", re.I)),
    (re.compile(r"IndexError|out of (range|bounds)", re.I), re.compile(r"\[|\.get\(|pop\(|at\(")),
    (re.compile(r"KeyError", re.I), re.compile(r"\[|\.get\(|pop\(")),
    (re.compile(r"hardcoded|credential|password", re.I), re.compile(r"[\"'`]")),
]

# AI-only findings from a small model are capped at this severity unless
# PR_SENTINEL_TRUST_AI=1 (e.g. when running a larger model). Findings that
# the static rules confirm keep their full severity.
AI_ONLY_MAX_SEVERITY = "medium"
TRUST_AI = os.getenv("PR_SENTINEL_TRUST_AI", "0") == "1"


def _claim_matches_code(issue: Issue) -> bool:
    claim = issue.description
    for claim_re, code_re in CLAIM_EVIDENCE:
        if claim_re.search(claim) and not code_re.search(issue.evidence):
            return False
    return True


def _first_sentences(text: str, n: int = 2) -> str:
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    return " ".join(sentences[:n])


def _match_file(name: str, files: list[FileDiff]) -> FileDiff | None:
    reviewed = [f for f in files if f.added_lines]
    for f in reviewed:
        if name == f.path:
            return f
    for f in reviewed:
        if name and (f.path.endswith("/" + name) or name.endswith(f.path) or
                     f.path.rsplit("/", 1)[-1] == name.rsplit("/", 1)[-1]):
            return f
    return reviewed[0] if len(reviewed) == 1 else None


def _ground_ai_issue(raw, files: list[FileDiff]) -> Issue | None:
    """Keep an AI finding only if it points at (or right next to) an added line."""
    f = _match_file(raw.file, files)
    if f is None or not raw.description.strip():
        return None
    added = {l.new_lineno: l for l in f.added_lines if l.content.strip()}
    line = added.get(raw.line)
    if line is None:  # tolerate an off-by-one line number from the model
        near = [n for n in added if abs(n - raw.line) <= 1]
        if not near:
            return None
        line = added[min(near, key=lambda n: abs(n - raw.line))]
    return Issue(
        severity=raw.severity, category=raw.category,
        description=raw.description.strip(), suggestion=raw.suggestion.strip(),
        evidence=line.content.strip(), file=f.path, line=line.new_lineno, source="ai",
    )


class AIUnavailable(Exception):
    pass


def _ask(prompt: str, schema_model, max_tokens: int):
    """Call the model, retrying once on malformed JSON. Returns None if output stays invalid."""
    for attempt in range(AI_ATTEMPTS):
        try:
            raw = model.generate_response(
                prompt, schema=schema_model.model_json_schema(),
                seed=42 + attempt, max_tokens=max_tokens,
            )
        except Exception as e:  # connection refused, model not pulled, timeout...
            raise AIUnavailable(f"{type(e).__name__}: {e}"[:300]) from e
        try:
            return schema_model.model_validate_json(raw)
        except (ValidationError, ValueError):
            continue
    return None


def _ai_review(files: list[FileDiff], static_issues: list[Issue]) -> tuple[list[Issue], str | None, AIStatus]:
    start = time.perf_counter()

    def status(state: str, detail: str | None = None) -> AIStatus:
        return AIStatus(model=model.MODEL_NAME, status=state, detail=detail,
                        latency_ms=int((time.perf_counter() - start) * 1000))

    try:
        review = _ask(build_review_prompt(files, static_issues), LLMReview, max_tokens=1536)
        summary = _ask(build_summary_prompt(files), LLMSummary, max_tokens=200)
    except AIUnavailable as e:
        return [], None, status("unavailable", str(e))

    if review is None:
        return [], None, status("invalid_output", "model did not return valid JSON")

    issues = []
    for r in review.issues:
        issue = _ground_ai_issue(r, files)
        if issue is None or not _claim_matches_code(issue):
            continue  # hallucinated: points at unchanged code or at code that can't do that
        if not TRUST_AI and SEVERITY_RANK[issue.severity] > SEVERITY_RANK[AI_ONLY_MAX_SEVERITY]:
            issue.severity = AI_ONLY_MAX_SEVERITY
        issues.append(issue)

    change_summary = _first_sentences(summary.change_summary) if summary else None
    return issues, change_summary, status("ok")


def _merge(static_issues: list[Issue], ai_issues: list[Issue]) -> list[Issue]:
    merged = list(static_issues)
    index = {(i.file, i.line, i.category): i for i in merged}
    for ai in ai_issues:
        key = (ai.file, ai.line, ai.category)
        if key in index:
            existing = index[key]
            if existing.source == "static":
                existing.source = "static+ai"  # both layers agree
            continue
        index[key] = ai
        merged.append(ai)
    merged.sort(key=lambda i: (-SEVERITY_RANK[i.severity], i.file or "", i.line or 0))
    return merged


def _build_summary(change_summary: str | None, changes: dict, issues: list[Issue]) -> str:
    if change_summary:
        what = change_summary
    else:
        paths = ", ".join(f["path"] for f in changes["files"][:3])
        more = "" if changes["files_changed"] <= 3 else f" and {changes['files_changed'] - 3} more"
        what = (
            f"Changes {changes['files_changed']} file(s) ({paths}{more}): "
            f"+{changes['lines_added']} / -{changes['lines_removed']} lines."
        )
    if not issues:
        return f"{what} No issues detected."
    top = issues[0]
    where = f" ({top.file}:{top.line})" if top.line else ""
    return (
        f"{what} Found {len(issues)} issue(s); most severe is {top.severity}: "
        f"{top.description}{where}"
    )


def review_code(diff: str, use_ai: bool = True) -> dict:
    if not diff or not diff.strip():
        raise ValueError("Empty code diff")

    files = parse_diff(diff) or _as_new_file(diff)
    changes = diff_stats(files)
    static_issues = run_static_checks(files)

    if use_ai and any(f.added_lines for f in files):
        ai_issues, change_summary, ai_status = _ai_review(files, static_issues)
    else:
        ai_issues, change_summary = [], None
        ai_status = AIStatus(model=model.MODEL_NAME, status="skipped",
                             detail="AI disabled" if not use_ai else "no added lines to review")

    issues = _merge(static_issues, ai_issues)
    score, level, factors = score_risk(issues, changes)

    return ReviewResult(
        summary=_build_summary(change_summary, changes, issues),
        risk_level=level,
        risk_score=score,
        risk_factors=factors,
        changes=changes,
        issues=issues,
        ai=ai_status,
    ).model_dump()
