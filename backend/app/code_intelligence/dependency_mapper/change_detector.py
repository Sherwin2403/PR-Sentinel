from pathlib import Path

from app.code_intelligence.dependency_mapper.python_parser import (
    extract_code_info,
)


def detect_changed_functions(
    project_path: str,
    diff_analysis: dict,
) -> dict:
    """
    Identify Python functions whose definitions contain added lines
    from a pull request diff.
    """
    root = Path(project_path).resolve()
    changed_functions = []
    analyzed_files = []

    for file_info in diff_analysis.get("files", []):
        relative_path = file_info["file"]

        if not relative_path.endswith(".py"):
            continue

        source_path = (root / relative_path).resolve()

        if not source_path.is_relative_to(root):
            continue

        if not source_path.is_file():
            continue

        try:
            source_code = source_path.read_text(encoding="utf-8")
            code_info = extract_code_info(source_code)
        except (OSError, UnicodeDecodeError, SyntaxError):
            continue

        added_ranges = file_info.get("added_line_ranges", [])
        added_line_numbers = {
            line
            for line_range in added_ranges
            for line in range(
                line_range["start"],
                line_range["end"] + 1,
            )
        }

        module = ".".join(Path(relative_path).with_suffix("").parts)

        for definition in code_info["definitions"]:
            if definition["type"] != "function_definition":
                continue

            start_line = definition["start_line"]
            end_line = definition["end_line"]

            changed_lines = sorted(
                line
                for line in added_line_numbers
                if start_line <= line <= end_line
            )

            if not changed_lines:
                continue

            scope = definition.get("scope")
            qualified_name = (
                f"{scope}.{definition['name']}"
                if scope
                else definition["name"]
            )

            changed_functions.append({
                "function": f"{module}.{qualified_name}",
                "file": relative_path,
                "start_line": start_line,
                "end_line": end_line,
                "changed_lines": changed_lines,
            })

        analyzed_files.append(relative_path)

    return {
        "changed_function_count": len(changed_functions),
        "changed_functions": changed_functions,
        "analyzed_files": analyzed_files,
    }
