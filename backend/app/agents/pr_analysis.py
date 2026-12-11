from app.services.diff_service import analyze_diff
from app.code_intelligence.dependency_mapper.change_detector import (
    detect_changed_functions,
)
from app.agents.dependency_mapper import analyze_dependencies


def analyze_pr_dependencies(
    project_path: str,
    diff: str,
) -> dict:
    # Step 1: Analyze the PR diff
    diff_analysis = analyze_diff(diff)

    # Step 2: Detect changed functions
    change_analysis = detect_changed_functions(
        project_path,
        diff_analysis,
    )

    # Step 3: Extract fully qualified function IDs
    changed_functions = [
        item["function"]
        for item in change_analysis["changed_functions"]
    ]

    # Step 4: Analyze dependencies
    dependency_analysis = analyze_dependencies(
        project_path,
        changed_functions,
    )

    return {
        "diff_analysis": diff_analysis,
        "change_analysis": change_analysis,
        "dependency_analysis": dependency_analysis,
    }
