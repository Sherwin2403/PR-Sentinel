"""PR Sentinel review pipeline.

    diff text (or a folder, for a baseline scan)
      -> parse_diff          (which lines changed, how much, which languages)
      -> run_static_checks   (deterministic rules: Python AST + per-language rule packs)
      -> LLM review          (chunked, riskiest files first; explains and finds what rules can't)
      -> merge + ground      (drop AI findings that don't point at changed code)
      -> score_risk          (deterministic 0-100 score with reasons)

If Ollama is down or returns garbage, the review still completes with the
static findings, and ``result["ai"]["status"]`` says what happened.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import os
import threading
from collections import OrderedDict
import re
import time
from pathlib import Path

from pydantic import ValidationError

from . import model
from .diff_parser import DiffLine, FileDiff, Hunk, diff_stats, parse_diff
from .languages import detect_language
from .prompts import build_review_prompt, build_summary_prompt, split_into_chunks
from .risk import SEVERITY_RANK, score_risk
from .schemas import AIStatus, Issue, LLMReview, LLMReviewWithSummary, LLMSummary, ReviewResult
from .sources import iter_source_files
from .static_checks import run_static_checks

AI_ATTEMPTS = 2
# Upper bound on LLM calls per review, so a 5,000-line legacy PR can't take an hour.
# Chunks are reviewed riskiest-first; static checks always cover everything.
MAX_AI_CHUNKS = int(os.getenv("PR_SENTINEL_MAX_AI_CHUNKS", "4"))


def _as_new_file(code: str, filename: str | None = None) -> list[FileDiff]:
    """Accept plain source code (not a diff) by treating it as a new file."""
    if not filename:
        try:
            ast.parse(code)
            filename = "snippet.py"
        except SyntaxError:
            filename = "snippet.txt"
    lines = [DiffLine("added", text, i) for i, text in enumerate(code.splitlines(), start=1)]
    return [FileDiff(path=filename, is_new=True, hunks=[Hunk(new_start=1, lines=lines)])]


# ---------------------------------------------------------------------------
# Keeping the AI honest
# ---------------------------------------------------------------------------

# Models sometimes report a bug type on a line that can't have it (e.g.
# "ZeroDivisionError" on a line with no division). If the claim names one of
# these bug types, the flagged line must contain the matching kind of code.
CLAIM_EVIDENCE = [
    (re.compile(r"zero|divi", re.I), re.compile(r"/|%|\bdiv|\bmod\b", re.I)),
    (re.compile(r"\bsql\b", re.I), re.compile(r"select|insert|update|delete|execute|query|cursor|exec", re.I)),
    (re.compile(r"command injection|shell", re.I),
     re.compile(r"system|popen|subprocess|exec|spawn|shell|command|`|process", re.I)),
    (re.compile(r"\beval\b", re.I), re.compile(r"eval|exec|function", re.I)),
    (re.compile(r"IndexError|out of (range|bounds)", re.I), re.compile(r"\[|\(|\.get\(|pop\(|at\(|substr|charAt", re.I)),
    (re.compile(r"KeyError", re.I), re.compile(r"\[|\.get\(|pop\(")),
    (re.compile(r"hardcoded|credential|password", re.I), re.compile(r"[\"'`]")),
    (re.compile(r"buffer overflow", re.I), re.compile(r"\[|cpy|cat|gets|printf|scanf|read|memcpy|MOVE", re.I)),
]

# Findings that only the AI reported are capped at this severity when the
# model is small (under 7B parameters): small models over-report. With a
# 7B+ model (e.g. the default 14B) the AI's severity is used as-is.
# PR_SENTINEL_TRUST_AI=1 / =0 overrides the automatic choice.
AI_ONLY_MAX_SEVERITY = "medium"


def _trust_ai() -> bool:
    override = os.getenv("PR_SENTINEL_TRUST_AI")
    if override in ("0", "1"):
        return override == "1"
    size = model.model_size_billions(model.active_model())
    return size is not None and size >= 7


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


# ---------------------------------------------------------------------------
# LLM review
# ---------------------------------------------------------------------------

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


def _chunk_priority(chunk: list[FileDiff], static_issues: list[Issue]) -> float:
    """Review the riskiest code first: static findings, sensitive paths, size."""
    paths = {f.path for f in chunk}
    flagged = sum(SEVERITY_RANK[i.severity] + 1 for i in static_issues if i.file in paths)
    sensitive = sum(1 for f in chunk if re.search(r"auth|login|password|payment|security|token", f.path, re.I))
    added = sum(len(f.added_lines) for f in chunk)
    return flagged * 10 + sensitive * 5 + min(added, 500) / 50


def _ai_review(files: list[FileDiff], static_issues: list[Issue],
               max_chunks: int = MAX_AI_CHUNKS) -> tuple[list[Issue], str | None, AIStatus]:
    start = time.perf_counter()
    chunks = split_into_chunks(files)
    chunks.sort(key=lambda c: _chunk_priority(c, static_issues), reverse=True)
    selected = chunks[:max_chunks]

    def status(state: str, detail: str | None = None, reviewed: int = 0) -> AIStatus:
        if len(chunks) > reviewed and state in ("ok", "partial"):
            skipped = len(chunks) - reviewed
            note = (f"AI reviewed {reviewed} of {len(chunks)} parts of this change "
                    f"(riskiest first); static checks covered all of it.")
            detail = f"{detail} {note}" if detail else note
            if state == "ok" and skipped:
                state = "partial"
        return AIStatus(model=model.active_model(), status=state, detail=detail,
                        latency_ms=int((time.perf_counter() - start) * 1000),
                        chunks_reviewed=reviewed, chunks_total=len(chunks))

    # One chunk (most PRs): ask for the summary in the same call, saving a round trip.
    combined = len(chunks) == 1
    schema = LLMReviewWithSummary if combined else LLMReview
    issues: list[Issue] = []
    change_summary: str | None = None
    reviewed = valid = 0
    for chunk in selected:
        try:
            review = _ask(build_review_prompt(chunk, static_issues, with_summary=combined),
                          schema, max_tokens=1024)
        except AIUnavailable as e:
            if reviewed == 0:
                return [], None, status("unavailable", str(e))
            return issues, None, status("partial", f"stopped early: {e}", reviewed)
        reviewed += 1
        if review is None:
            continue
        valid += 1
        if combined and review.change_summary.strip():
            change_summary = _first_sentences(review.change_summary)
        trust = _trust_ai()
        for r in review.issues:
            issue = _ground_ai_issue(r, chunk)
            if issue is None or not _claim_matches_code(issue):
                continue  # hallucinated: points at unchanged code or at code that can't do that
            if not trust and SEVERITY_RANK[issue.severity] > SEVERITY_RANK[AI_ONLY_MAX_SEVERITY]:
                issue.severity = AI_ONLY_MAX_SEVERITY
            issues.append(issue)

    if not combined:
        try:
            summary = _ask(build_summary_prompt(files), LLMSummary, max_tokens=200)
        except AIUnavailable:
            summary = None
        change_summary = _first_sentences(summary.change_summary) if summary else None

    if valid == 0:
        return [], change_summary, status("invalid_output", "model did not return valid JSON")
    return issues, change_summary, status("ok", reviewed=reviewed)


# ---------------------------------------------------------------------------
# Assembling the result
# ---------------------------------------------------------------------------

def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{4,}", text.lower())}


def _same_finding(a: Issue, b: Issue) -> bool:
    """Same line and either the same category or clearly the same problem described."""
    if (a.file, a.line) != (b.file, b.line):
        return False
    if a.category == b.category:
        return True
    wa, wb = _words(a.description), _words(b.description)
    return bool(wa and wb) and len(wa & wb) / min(len(wa), len(wb)) >= 0.5


def _merge(static_issues: list[Issue], ai_issues: list[Issue]) -> list[Issue]:
    merged = list(static_issues)
    for ai in ai_issues:
        match = next((m for m in merged if _same_finding(m, ai)), None)
        if match is not None:
            if match.source == "static":
                match.source = "static+ai"  # both layers agree
            continue
        merged.append(ai)
    merged.sort(key=lambda i: (-SEVERITY_RANK[i.severity], i.file or "", i.line or 0))
    return merged


def _build_summary(change_summary: str | None, changes: dict, issues: list[Issue],
                   scan: bool = False) -> str:
    if scan:
        langs = ", ".join(changes.get("languages", {}))
        what = (f"Scanned {changes['files_changed']} file(s), {changes['lines_added']} lines"
                + (f" ({langs})." if langs else "."))
    elif change_summary:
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


def _review(files: list[FileDiff], use_ai: bool, max_chunks: int = MAX_AI_CHUNKS,
            scan: bool = False) -> dict:
    changes = diff_stats(files, include_lines=not scan)   # whole-folder scans: stats only
    static_issues = run_static_checks(files)

    if use_ai and any(f.reviewable for f in files):
        ai_issues, change_summary, ai_status = _ai_review(files, static_issues, max_chunks)
    else:
        ai_issues, change_summary = [], None
        ai_status = AIStatus(model=model.active_model(), status="skipped",
                             detail="AI disabled" if not use_ai else
                             "nothing for the AI to review: no added code (documentation, "
                             "generated and binary files are skipped)")

    issues = _merge(static_issues, ai_issues)
    score, level, factors = score_risk(issues, changes, include_size=not scan)

    return ReviewResult(
        summary=_build_summary(change_summary, changes, issues, scan),
        risk_level=level,
        risk_score=score,
        risk_factors=factors,
        changes=changes,
        issues=issues,
        ai=ai_status,
    ).model_dump()


# Reviewing the same diff twice (re-running a demo, a retried request) returns the
# stored result instead of waiting for the model again. PR_SENTINEL_CACHE_SIZE=0 turns it off.
CACHE_SIZE = int(os.getenv("PR_SENTINEL_CACHE_SIZE", "64"))
_cache: OrderedDict[str, dict] = OrderedDict()
_cache_lock = threading.Lock()


def clear_cache() -> None:
    with _cache_lock:
        _cache.clear()


def _cache_key(diff: str, use_ai: bool, filename: str | None) -> str:
    raw = "\0".join([model.active_model(), str(use_ai), filename or "", diff])
    return hashlib.sha256(raw.encode("utf-8", "surrogatepass")).hexdigest()


def review_code(diff: str, use_ai: bool = True, filename: str | None = None) -> dict:
    """Review a unified diff (git, SVN, plain diff -u). Plain source code is accepted too;
    pass ``filename`` so its language is known (e.g. "payroll.cbl")."""
    if not diff or not diff.strip():
        raise ValueError("Empty code diff")

    key = _cache_key(diff, use_ai, filename)
    with _cache_lock:
        if key in _cache:
            _cache.move_to_end(key)
            return copy.deepcopy(_cache[key])

    files = [] if filename else parse_diff(diff)
    # Only treat it as a diff if it really contains changes (a shell script with a
    # `diff a b` line is still just a shell script).
    if not any(f.hunks or f.is_binary or f.is_renamed for f in files):
        files = _as_new_file(diff, filename)
    result = _review(files, use_ai)

    # Keep only complete results: if Ollama was down, the next try should ask it again.
    if CACHE_SIZE > 0 and result["ai"]["status"] in ("ok", "skipped"):
        with _cache_lock:
            _cache[key] = copy.deepcopy(result)
            while len(_cache) > CACHE_SIZE:
                _cache.popitem(last=False)
    return result


def scan_path(root: str | Path, use_ai: bool = False, max_files: int = 2000,
              max_ai_chunks: int = MAX_AI_CHUNKS) -> dict:
    """Baseline scan of an existing codebase (no PR needed): every file is reviewed as if
    newly added. Static checks cover all files; with ``use_ai`` the riskiest parts also get
    an AI review. Useful as a first audit of a legacy project before reviewing its PRs."""
    files = [_as_new_file(text, rel)[0] for rel, text in iter_source_files(root, max_files)]
    if not files:
        raise ValueError(f"No source files found under {root}")
    result = _review(files, use_ai, max_chunks=max_ai_chunks, scan=True)
    result["changes"]["mode"] = "scan"
    return result


__all__ = ["review_code", "scan_path", "detect_language"]
