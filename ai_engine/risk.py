"""Deterministic risk score (0-100) with human-readable reasons.

The score is computed in code, not by the LLM, so the same PR always gets
the same score and every point can be explained.
"""

from __future__ import annotations

from .schemas import Issue

SEVERITY_POINTS = {"critical": 40, "high": 25, "medium": 10, "low": 3}
SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2, "critical": 3}


def score_risk(issues: list[Issue], changes: dict,
               include_size: bool = True) -> tuple[int, str, list[str]]:
    score = 0
    factors: list[str] = []

    for sev in ("critical", "high", "medium", "low"):
        n = sum(1 for i in issues if i.severity == sev)
        if n:
            pts = SEVERITY_POINTS[sev] * n
            score += pts
            factors.append(f"{n} {sev}-severity issue(s) (+{pts})")

    size = changes.get("total_lines_changed", 0) if include_size else 0
    for threshold, pts in ((500, 20), (200, 10), (50, 5)):
        if size > threshold:
            score += pts
            factors.append(f"Large change: {size} lines changed (+{pts})")
            break

    sensitive = [f["path"] for f in changes.get("files", []) if f.get("sensitive")]
    if sensitive and include_size:
        score += 10
        factors.append(f"Touches sensitive files: {', '.join(sensitive[:5])} (+10)")

    score = min(score, 100)

    level = "high" if score >= 50 else "medium" if score >= 20 else "low"
    # A single critical/high issue is never "low" risk, whatever the score.
    worst = max((SEVERITY_RANK[i.severity] for i in issues), default=-1)
    if worst >= SEVERITY_RANK["high"]:
        level = "high"
    elif worst == SEVERITY_RANK["medium"] and level == "low":
        level = "medium"

    if not factors:
        factors.append("Small change with no detected issues")
    return score, level, factors
