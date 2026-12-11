from typing import Literal

from pydantic import BaseModel, Field

Severity = Literal["low", "medium", "high", "critical"]
Category = Literal["bug", "security", "performance", "maintainability"]
RiskLevel = Literal["low", "medium", "high"]


# --------------------------------------------------------------------------
# What we ask the LLM to produce.
#
# Field ORDER matters: with structured output the model writes fields in
# schema order. "analysis" comes first so the model reasons line by line
# BEFORE it lists issues, and there is no risk/summary field up front that
# would let it commit to "no problems" before looking at the code.
# --------------------------------------------------------------------------
class LLMIssue(BaseModel):
    file: str
    line: int
    category: Category
    severity: Severity
    description: str
    suggestion: str


class LLMReview(BaseModel):
    analysis: str
    issues: list[LLMIssue]


class LLMReviewWithSummary(LLMReview):
    """Review and summary in ONE call for diffs that fit in one prompt.
    The summary comes last so it doesn't bias the review. Saves a second round trip."""
    change_summary: str


class LLMSummary(BaseModel):
    change_summary: str


# --------------------------------------------------------------------------
# What PR Sentinel returns to the rest of the system.
# --------------------------------------------------------------------------
class Issue(BaseModel):
    severity: Severity
    category: Category
    description: str
    evidence: str
    suggestion: str
    file: str | None = None
    line: int | None = None
    source: Literal["static", "ai", "static+ai"] = "ai"
    rule: str | None = None


class AIStatus(BaseModel):
    model: str
    status: Literal["ok", "partial", "unavailable", "invalid_output", "skipped"]
    detail: str | None = None
    latency_ms: int | None = None
    chunks_reviewed: int | None = None   # big diffs are reviewed in parts, riskiest first
    chunks_total: int | None = None


class ReviewResult(BaseModel):
    summary: str
    risk_level: RiskLevel
    risk_score: int = Field(ge=0, le=100)
    risk_factors: list[str]
    changes: dict
    issues: list[Issue]
    ai: AIStatus
