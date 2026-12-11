
from pydantic import BaseModel, Field, ConfigDict


class PullRequestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    repository: str = Field(..., min_length=3)
    pr_number: int = Field(..., gt=0)
    title: str = Field(..., min_length=1)
    description: str | None = None
    base_branch: str = Field(..., min_length=1)
    head_branch: str = Field(..., min_length=1)
    diff: str = Field(..., min_length=1)


class PullRequestResponse(BaseModel):
    message: str
    status: str
    repository: str
    pr_number: int
    diff_analysis: dict
    impact_analysis: dict
    security_analysis: dict
    ai_review: dict
    dependency_analysis: dict
    analysis_id: int | None = None   # id in the analysis history (None if it couldn't be saved)
