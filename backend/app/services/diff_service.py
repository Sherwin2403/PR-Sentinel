
def analyze_diff(diff: str) -> dict:
    files = []
    current_file = None
    added_lines = 0
    removed_lines = 0

    def save_current_file():
        nonlocal current_file

        if current_file is not None:
            current_file["added_lines"] = current_file.pop("_added")
            current_file["removed_lines"] = current_file.pop("_removed")
            files.append(current_file)
            current_file = None

    for line in diff.splitlines():
        if line.startswith("diff --git "):
            save_current_file()

            parts = line.split(" b/", 1)
            file_path = parts[1] if len(parts) == 2 else "unknown"

            current_file = {
                "file": file_path,
                "_added": 0,
                "_removed": 0
            }

        elif line.startswith("+++ "):
            if current_file is None:
                current_file = {
                    "file": line[4:].removeprefix("b/"),
                    "_added": 0,
                    "_removed": 0
                }

            elif line[4:] != "/dev/null":
                current_file["file"] = line[4:].removeprefix("b/")

        elif line.startswith("--- "):
            if current_file is None:
                current_file = {
                    "file": line[4:].removeprefix("a/"),
                    "_added": 0,
                    "_removed": 0
                }

        elif line.startswith("+") and not line.startswith("+++"):
            if current_file is not None:
                current_file["_added"] += 1
                added_lines += 1

        elif line.startswith("-") and not line.startswith("---"):
            if current_file is not None:
                current_file["_removed"] += 1
                removed_lines += 1

    save_current_file()

    return {
        "changed_files": len(files),
        "total_additions": added_lines,
        "total_deletions": removed_lines,
        "files": files
    }
