
from concurrent.futures import ThreadPoolExecutor

import httpx

from app.schemas.pull_request import (
    PullRequestRequest,
    PullRequestResponse,
)

from app.services.diff_service import analyze_diff
from app.services.impact_service import analyze_impact
from app.services.security_service import analyze_security
from app.services.github_service import fetch_pr_source

from app.agents.pr_analysis import analyze_pr_dependencies
from ai_engine.reviewer import review_code


def process_pull_request(
    request: PullRequestRequest,
) -> PullRequestResponse:

    # 1. Existing analyses
    diff_analysis = analyze_diff(request.diff)
    impact_analysis = analyze_impact(diff_analysis)
    security_analysis = analyze_security(request.diff)

    # The AI review waits on the model and the dependency check waits on GitHub;
    # run them side by side instead of one after the other.
    executor = ThreadPoolExecutor(max_workers=1)
    ai_future = executor.submit(review_code, request.diff)
    executor.shutdown(wait=False)

    # 2. Dependency analysis
    python_files_changed = any(
        file_info["file"].endswith(".py")
        for file_info in diff_analysis.get("files", [])
    )

    if not python_files_changed:
        dependency_analysis = {
            "status": "skipped",
            "reason": "No changed Python files were identified in the diff.",
            "total_nodes": 0,
            "total_dependencies": 0,
            "analysis": [],
            "change_analysis": {
                "changed_function_count": 0,
                "changed_functions": [],
                "analyzed_files": [],
            },
        }
    else:
        try:
            with fetch_pr_source(
                request.repository,
                request.pr_number,
            ) as source_path:

                pipeline_result = analyze_pr_dependencies(
                    str(source_path),
                    request.diff,
                )

                dependency_analysis = {
                    "status": "completed",
                    "change_analysis": pipeline_result["change_analysis"],
                    **pipeline_result["dependency_analysis"],
                }

        except (
            httpx.HTTPError,
            ValueError,
            RuntimeError,
            OSError,
        ):
            dependency_analysis = {
                "status": "unavailable",
                "reason": "PR source retrieval or dependency analysis failed.",
                "total_nodes": 0,
                "total_dependencies": 0,
                "analysis": [],
                "change_analysis": {
                    "changed_function_count": 0,
                    "changed_functions": [],
                    "analyzed_files": [],
                },
            }

    ai_review = ai_future.result()

    # 3. Return the complete PR analysis
    return PullRequestResponse(
        message="Pull Request analysis completed successfully.",
        status="completed",
        repository=request.repository,
        pr_number=request.pr_number,
        diff_analysis=diff_analysis,
        impact_analysis=impact_analysis,
        security_analysis=security_analysis,
        ai_review=ai_review,
        dependency_analysis=dependency_analysis,
    )
