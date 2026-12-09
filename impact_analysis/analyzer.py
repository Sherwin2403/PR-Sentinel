
import ast
from pathlib import Path

from impact_analysis.dependency_mapper import DependencyMapper


def get_changed_line_numbers(diff_text: str, target_file: str) -> set:
    """Extract changed line numbers from a unified Git diff."""

    changed_lines = set()
    current_file = None
    new_line_number = None

    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            parts = line.split(" b/", 1)
            current_file = parts[1] if len(parts) == 2 else None
            new_line_number = None

        elif line.startswith("@@"):
            try:
                header = line.split("@@")[1].strip()
                _, new_part = header.split()
                new_line_number = int(
                    new_part.split(",")[0].lstrip("+")
                )
            except (ValueError, IndexError):
                new_line_number = None

        elif current_file == target_file and new_line_number is not None:
            if line.startswith("+") and not line.startswith("+++"):
                changed_lines.add(new_line_number)
                new_line_number += 1

            elif line.startswith("-") and not line.startswith("---"):
                # A deletion has no new-file line number.
                # The next surviving or added line is the useful location.
                continue

            elif line.startswith(" "):
                new_line_number += 1

    return changed_lines


def find_changed_functions(file_path: Path, changed_lines: set) -> list:
    """Find functions containing changed lines."""

    try:
        source = file_path.read_text(encoding="utf-8")
        tree = ast.parse(source)
    except (OSError, SyntaxError, UnicodeDecodeError):
        return []

    changed_functions = []

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end_line = getattr(node, "end_lineno", node.lineno)

            if any(
                node.lineno <= line <= end_line
                for line in changed_lines
            ):
                changed_functions.append(node.name)

    return changed_functions


def analyze_impact(
    diff_analysis: dict,
    repository_path: str = ".",
    diff_text: str = None
) -> dict:
    """Analyze changed functions and their direct and indirect callers."""

    root = Path(repository_path).resolve()
    changed_files = diff_analysis.get("files", [])

    mapper = DependencyMapper()
    mapper.analyze_directory(root)

    affected_functions = []
    processed = set()

    for file_info in changed_files:
        relative_path = file_info.get("file", "").replace("\\", "/")

        if Path(relative_path).suffix != ".py":
            continue

        absolute_path = (root / relative_path).resolve()

        if root not in absolute_path.parents:
            continue

        if not absolute_path.is_file():
            continue

        if diff_text is not None:
            changed_lines = get_changed_line_numbers(
                diff_text, relative_path
            )

            changed_names = find_changed_functions(
                absolute_path, changed_lines
            )
        else:
            changed_names = [
                info.name
                for function_id, info in mapper.functions.items()
                if info.file_path.endswith(relative_path)
            ]

        for function_name in changed_names:
            matching_functions = [
                function_id
                for function_id, info in mapper.functions.items()
                if info.name == function_name
                and info.file_path.replace("\\", "/").endswith(relative_path)
            ]

            for function_id in matching_functions:
                if function_id in processed:
                    continue

                processed.add(function_id)

                callers = mapper.get_affected_functions(function_id)

                affected_functions.append({
                    "function": function_id,
                    "file": relative_path,
                    "affected_callers": sorted(callers)
                })

    total_affected = sum(
        len(item["affected_callers"])
        for item in affected_functions
    )

    if total_affected == 0:
        impact_level = "low"
    elif total_affected <= 5:
        impact_level = "medium"
    else:
        impact_level = "high"

    return {
        "changed_files": len(changed_files),
        "affected_functions": affected_functions,
        "total_affected_functions": total_affected,
        "impact_level": impact_level
    }
