
def analyze_impact(diff_analysis: dict) -> dict:
    changed_files = diff_analysis["changed_files"]
    additions = diff_analysis["total_additions"]
    deletions = diff_analysis["total_deletions"]

    total_changes = additions + deletions

    if changed_files == 0:
        impact_level = "none"
    elif changed_files >= 10 or total_changes >= 300:
        impact_level = "high"
    elif changed_files >= 5 or total_changes >= 100:
        impact_level = "medium"
    else:
        impact_level = "low"

    return {
        "impact_level": impact_level,
        "changed_files": changed_files,
        "total_changes": total_changes,
        "affected_files": [
            file["file"] for file in diff_analysis["files"]
        ]
    }
