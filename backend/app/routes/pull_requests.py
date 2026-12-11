
from fastapi import APIRouter, status

from app.schemas.pull_request import (
    PullRequestRequest,
    PullRequestResponse
)

from app.services.history_service import save_analysis
from app.services.review_service import process_pull_request


router = APIRouter(
    prefix="/api/v1/pull-request",
    tags=["Pull Requests"]
)


@router.post(
    "/analyze",
    response_model=PullRequestResponse,
    status_code=status.HTTP_202_ACCEPTED
)
def analyze_pull_request(
    request: PullRequestRequest
) -> PullRequestResponse:

    response = process_pull_request(request)
    # Keep the report so the dashboard's History page can reopen it later.
    response.analysis_id = save_analysis(request.model_dump(), response.model_dump())
    return response
