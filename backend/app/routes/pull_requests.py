
from fastapi import APIRouter, status

from app.schemas.pull_request import (
    PullRequestRequest,
    PullRequestResponse
)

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

    return process_pull_request(request)
