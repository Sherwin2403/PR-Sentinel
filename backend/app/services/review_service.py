
from app.schemas.pull_request import (
    PullRequestRequest,
    PullRequestResponse
)

from app.services.diff_service import analyze_diff
from app.services.impact_service import analyze_impact
from app.services.security_service import analyze_security


def process_pull_request(
    request: PullRequestRequest
) -> PullRequestResponse:

    diff_analysis = analyze_diff(request.diff)

    impact_analysis = analyze_impact(diff_analysis)

    security_analysis = analyze_security(request.diff)

    return PullRequestResponse(
        message="Pull Request analysis completed successfully.",
        status="completed",
        repository=request.repository,
        pr_number=request.pr_number,
        diff_analysis=diff_analysis,
        impact_analysis=impact_analysis,
        security_analysis=security_analysis
    )
