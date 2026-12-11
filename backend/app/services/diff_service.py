import re


HUNK_PATTERN = re.compile(
    r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@"
)


def group_line_ranges(line_numbers: list[int]) -> list[dict]:
    """Group consecutive line numbers into start/end ranges."""
    if not line_numbers:
        return []

    numbers = sorted(set(line_numbers))
    ranges = []

    start = previous = numbers[0]

    for number in numbers[1:]:
        if number == previous + 1:
            previous = number
            continue

        ranges.append({"start": start, "end": previous})
        start = previous = number

    ranges.append({"start": start, "end": previous})
    return ranges


def clean_path(raw: str, prefix: str) -> str:
    """File name from a ---/+++ line. Git adds a tab after names that contain spaces
    ("+++ b/README (1).md<TAB>") and plain diff -u adds a tab and a timestamp."""
    return raw.split("\t", 1)[0].strip().strip('"').removeprefix(prefix)


def analyze_diff(diff: str) -> dict:
    files = []
    current_file = None

    added_lines = 0
    removed_lines = 0

    old_line = None
    new_line = None

    def save_current_file():
        nonlocal current_file

        if current_file is not None:
            current_file["added_lines"] = current_file.pop("_added")
            current_file["removed_lines"] = current_file.pop("_removed")

            current_file["added_line_ranges"] = group_line_ranges(
                current_file.pop("_added_numbers")
            )
            current_file["removed_line_ranges"] = group_line_ranges(
                current_file.pop("_removed_numbers")
            )

            files.append(current_file)
            current_file = None

    def create_file(file_path: str):
        return {
            "file": file_path,
            "_added": 0,
            "_removed": 0,
            "_added_numbers": [],
            "_removed_numbers": [],
        }

    for line in diff.splitlines():

        if line.startswith("diff --git "):
            save_current_file()

            parts = line.split(" b/", 1)
            file_path = parts[1] if len(parts) == 2 else "unknown"

            current_file = create_file(file_path)
            old_line = None
            new_line = None

        elif line.startswith("+++ "):
            if current_file is None:
                current_file = create_file(
                    clean_path(line[4:], "b/")
                )
            elif clean_path(line[4:], "b/") != "/dev/null":
                current_file["file"] = clean_path(line[4:], "b/")

        elif line.startswith("--- "):
            if current_file is None:
                current_file = create_file(
                    clean_path(line[4:], "a/")
                )

        else:
            hunk_match = HUNK_PATTERN.match(line)

            if hunk_match:
                old_line = int(hunk_match.group(1))
                new_line = int(hunk_match.group(3))
                continue

            if current_file is None:
                continue

            if line.startswith("+"):
                current_file["_added"] += 1
                added_lines += 1

                if new_line is not None:
                    current_file["_added_numbers"].append(new_line)
                    new_line += 1

            elif line.startswith("-"):
                current_file["_removed"] += 1
                removed_lines += 1

                if old_line is not None:
                    current_file["_removed_numbers"].append(old_line)
                    old_line += 1

            elif line.startswith(" "):
                if old_line is not None:
                    old_line += 1
                if new_line is not None:
                    new_line += 1

    save_current_file()

    return {
        "changed_files": len(files),
        "total_additions": added_lines,
        "total_deletions": removed_lines,
        "files": files,
    }
