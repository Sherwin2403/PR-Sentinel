"""Parse unified diffs (``git diff`` output) into a structure the reviewer can use.

We need two things from a diff:
  * which lines were added (with their line numbers in the new file), so
    findings can point at exact lines and so we only review *changed* code;
  * size statistics, which feed the "how much does this PR change" report
    and the risk score.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

HUNK_HEADER = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")

LANGUAGES = {
    ".py": "python",
    ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript",
    ".ts": "typescript", ".tsx": "typescript",
    ".java": "java", ".kt": "kotlin",
    ".c": "c", ".h": "c", ".cpp": "cpp", ".cc": "cpp", ".hpp": "cpp",
    ".cs": "csharp", ".go": "go", ".rs": "rust", ".rb": "ruby", ".php": "php",
    ".sql": "sql", ".sh": "shell",
}


@dataclass
class DiffLine:
    kind: str          # "added", "removed" or "context"
    content: str
    new_lineno: int | None  # line number in the new file (None for removed)


@dataclass
class Hunk:
    new_start: int
    lines: list[DiffLine] = field(default_factory=list)


@dataclass
class FileDiff:
    path: str
    old_path: str | None = None
    is_new: bool = False
    is_deleted: bool = False
    hunks: list[Hunk] = field(default_factory=list)

    @property
    def language(self) -> str:
        for ext, lang in LANGUAGES.items():
            if self.path.lower().endswith(ext):
                return lang
        return "unknown"

    @property
    def added_lines(self) -> list[DiffLine]:
        return [l for h in self.hunks for l in h.lines if l.kind == "added"]

    @property
    def removed_lines(self) -> list[DiffLine]:
        return [l for h in self.hunks for l in h.lines if l.kind == "removed"]


def _strip_prefix(path: str) -> str:
    path = path.strip().split("\t")[0]
    if path.startswith(("a/", "b/")):
        return path[2:]
    return path


def parse_diff(text: str) -> list[FileDiff]:
    files: list[FileDiff] = []
    current: FileDiff | None = None
    hunk: Hunk | None = None
    old_left = new_left = 0
    new_no = 0

    for raw in text.splitlines():
        # Inside a hunk: consume lines until the header's line counts run out.
        if hunk is not None and (old_left > 0 or new_left > 0):
            if raw.startswith("\\"):  # "\ No newline at end of file"
                continue
            tag, body = (raw[:1], raw[1:]) if raw else (" ", "")
            if tag == "+":
                hunk.lines.append(DiffLine("added", body, new_no))
                new_no += 1
                new_left -= 1
                continue
            if tag == "-":
                hunk.lines.append(DiffLine("removed", body, None))
                old_left -= 1
                continue
            if tag == " ":
                hunk.lines.append(DiffLine("context", body, new_no))
                new_no += 1
                old_left -= 1
                new_left -= 1
                continue
            # Anything else means the hunk header lied; fall through.
            hunk = None

        if raw.startswith("diff --git "):
            parts = raw.split(" b/", 1)
            path = parts[1] if len(parts) == 2 else raw.split()[-1]
            current = FileDiff(path=_strip_prefix(path))
            files.append(current)
            hunk = None
        elif raw.startswith("--- "):
            if current is None:  # diff without "diff --git" header
                current = FileDiff(path="")
                files.append(current)
            src = raw[4:].strip()
            if src == "/dev/null":
                current.is_new = True
            else:
                current.old_path = _strip_prefix(src)
        elif raw.startswith("+++ ") and current is not None:
            dst = raw[4:].strip()
            if dst == "/dev/null":
                current.is_deleted = True
                current.path = current.path or (current.old_path or "")
            else:
                current.path = _strip_prefix(dst)
        elif raw.startswith("new file mode") and current is not None:
            current.is_new = True
        elif raw.startswith("deleted file mode") and current is not None:
            current.is_deleted = True
        elif (m := HUNK_HEADER.match(raw)) and current is not None:
            old_left = int(m.group(2)) if m.group(2) is not None else 1
            new_left = int(m.group(4)) if m.group(4) is not None else 1
            new_no = int(m.group(3)) or 1
            if m.group(1) == "0" and old_left == 0:
                current.is_new = True  # "@@ -0,0 ..." means the file did not exist
            hunk = Hunk(new_start=new_no)
            current.hunks.append(hunk)

    return files


SENSITIVE_PATH = re.compile(
    r"(auth|login|password|secret|token|crypto|security|payment|billing|"
    r"permission|session|\.env|config|settings|migration|dockerfile|"
    r"\.github/workflows|requirements|package\.json)",
    re.IGNORECASE,
)


def diff_stats(files: list[FileDiff]) -> dict:
    per_file = []
    for f in files:
        status = "added" if f.is_new else "deleted" if f.is_deleted else "modified"
        per_file.append({
            "path": f.path,
            "status": status,
            "language": f.language,
            "lines_added": len(f.added_lines),
            "lines_removed": len(f.removed_lines),
            "sensitive": bool(SENSITIVE_PATH.search(f.path)),
        })
    added = sum(p["lines_added"] for p in per_file)
    removed = sum(p["lines_removed"] for p in per_file)
    return {
        "files_changed": len(per_file),
        "lines_added": added,
        "lines_removed": removed,
        "total_lines_changed": added + removed,
        "files": per_file,
    }
