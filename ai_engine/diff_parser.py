"""Parse unified diffs into a structure the reviewer can use.

Accepts the formats real (and legacy) projects produce:
  * ``git diff`` / GitHub PR diffs, including renames, binary files and quoted paths,
  * SVN diffs (``Index:`` headers, ``(revision N)`` / ``(working copy)`` labels),
  * plain ``diff -u`` / ``diff -ruN`` output and Perforce-style ``====`` headers,
  * Windows (CRLF) line endings.

We need two things from a diff:
  * which lines were added (with their line numbers in the new file), so
    findings can point at exact lines and so we only review *changed* code;
  * size statistics, which feed the "how much does this PR change" report
    and the risk score.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from .languages import DOC_LANGUAGES, LEGACY_LANGUAGES, detect_language, is_generated

HUNK_HEADER = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
PATH_LABEL = re.compile(r"\s+\((revision \d+|working copy|nonexistent|added|deleted)\)\s*$", re.I)
NEW_FILE_LABEL = re.compile(r"\((nonexistent|revision 0|added)\)", re.I)


@dataclass
class DiffLine:
    kind: str          # "added", "removed" or "context"
    content: str
    new_lineno: int | None  # line number in the new file (None for removed)
    old_lineno: int | None = None  # line number in the old file (None for added)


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
    is_renamed: bool = False
    is_binary: bool = False
    hunks: list[Hunk] = field(default_factory=list)
    _saw_old_header: bool = False

    @property
    def language(self) -> str:
        return detect_language(self.path)

    @property
    def is_generated(self) -> bool:
        return is_generated(self.path)

    @property
    def added_lines(self) -> list[DiffLine]:
        return [l for h in self.hunks for l in h.lines if l.kind == "added"]

    @property
    def removed_lines(self) -> list[DiffLine]:
        return [l for h in self.hunks for l in h.lines if l.kind == "removed"]

    @property
    def reviewable(self) -> bool:
        """Worth sending to the AI: added lines of code or configuration (not docs)."""
        return (not (self.is_deleted or self.is_binary or self.is_generated)
                and self.language not in DOC_LANGUAGES and bool(self.added_lines))


def _clean_path(path: str) -> str:
    path = path.strip().split("\t")[0]
    path = PATH_LABEL.sub("", path).strip()
    if len(path) >= 2 and path[0] == path[-1] == '"':
        path = path[1:-1]
    if path.startswith(("a/", "b/")):
        path = path[2:]
    return path


def parse_diff(text: str) -> list[FileDiff]:
    files: list[FileDiff] = []
    current: FileDiff | None = None
    hunk: Hunk | None = None
    old_left = new_left = 0
    new_no = old_no = 0

    def start(path: str = "") -> FileDiff:
        nonlocal current, hunk
        current = FileDiff(path=path)
        files.append(current)
        hunk = None
        return current

    for raw in text.splitlines():
        raw = raw.rstrip("\r")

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
                hunk.lines.append(DiffLine("removed", body, None, old_no))
                old_no += 1
                old_left -= 1
                continue
            if tag == " ":
                hunk.lines.append(DiffLine("context", body, new_no, old_no))
                new_no += 1
                old_no += 1
                old_left -= 1
                new_left -= 1
                continue
            hunk = None  # the hunk header's counts were wrong; treat as a header line

        if raw.startswith("diff --git "):
            rest = raw[len("diff --git "):]
            m = re.match(r'^"?a/(.+?)"? "?b/(.+?)"?$', rest)
            start(_clean_path(m.group(2)) if m else _clean_path(rest.split()[-1]))
        elif raw.startswith("Index: "):                      # SVN
            start(_clean_path(raw[len("Index: "):]))
        elif raw.startswith("==== ") and raw.rstrip().endswith("===="):  # Perforce
            start(_clean_path(raw.strip("= ").split("#")[0]))
        elif raw.startswith("diff ") and not raw.startswith("diff --git"):  # diff -ruN a b
            start(_clean_path(raw.split()[-1]))
        elif raw.startswith("--- "):
            if current is None or current.hunks or current._saw_old_header:
                start()                                      # plain diff: no header line
            current._saw_old_header = True
            src = raw[4:]
            if src.strip() == "/dev/null" or NEW_FILE_LABEL.search(src):
                current.is_new = True
            else:
                current.old_path = _clean_path(src)
        elif raw.startswith("+++ ") and current is not None:
            dst = raw[4:]
            if dst.strip() == "/dev/null":
                current.is_deleted = True
                current.path = current.path or (current.old_path or "")
            else:
                current.path = _clean_path(dst)
        elif current is not None and raw.startswith("new file mode"):
            current.is_new = True
        elif current is not None and raw.startswith("deleted file mode"):
            current.is_deleted = True
        elif current is not None and raw.startswith("rename from "):
            current.old_path, current.is_renamed = raw[len("rename from "):].strip(), True
        elif current is not None and raw.startswith("rename to "):
            current.path, current.is_renamed = raw[len("rename to "):].strip(), True
        elif current is not None and (raw.startswith("Binary files ") or raw == "GIT binary patch"):
            current.is_binary = True
        elif (m := HUNK_HEADER.match(raw)) and current is not None:
            old_left = int(m.group(2)) if m.group(2) is not None else 1
            new_left = int(m.group(4)) if m.group(4) is not None else 1
            new_no = int(m.group(3)) or 1
            old_no = int(m.group(1)) or 1
            if m.group(1) == "0" and old_left == 0:
                current.is_new = True  # "@@ -0,0 ..." means the file did not exist
            hunk = Hunk(new_start=new_no)
            current.hunks.append(hunk)

    return [f for f in files if f.path or f.hunks]


SENSITIVE_PATH = re.compile(
    r"(auth|login|password|secret|token|crypto|security|payment|billing|"
    r"permission|session|\.env|config|settings|migration|dockerfile|"
    r"\.github/workflows|requirements|package\.json)",
    re.IGNORECASE,
)


def _status(f: FileDiff) -> str:
    if f.is_binary:
        return "binary"
    if f.is_new:
        return "added"
    if f.is_deleted:
        return "deleted"
    if f.is_renamed:
        return "renamed"
    return "modified"


# Caps on the changed lines returned for display, so a huge PR doesn't make a huge response.
MAX_VIEW_LINES_PER_FILE = 1500
MAX_VIEW_LINES_TOTAL = 8000


def _view_hunks(f: FileDiff, budget: int) -> tuple[list[dict], int]:
    """The file's hunks as plain dicts for display: [{"header", "lines": [{kind, old, new, text}]}]."""
    out, used = [], 0
    limit = min(budget, MAX_VIEW_LINES_PER_FILE)
    for h in f.hunks:
        if used >= limit:
            break
        lines = h.lines[: limit - used]
        used += len(lines)
        out.append({
            "new_start": h.new_start,
            "lines": [{"kind": l.kind, "old": l.old_lineno, "new": l.new_lineno, "text": l.content}
                      for l in lines],
        })
    return out, used


def diff_stats(files: list[FileDiff], include_lines: bool = False) -> dict:
    """Change statistics. With ``include_lines``, each file also carries its changed lines
    ("hunks") so a UI can show the diff; generated and binary files are left out."""
    per_file = []
    budget = MAX_VIEW_LINES_TOTAL
    for f in files:
        per_file.append({
            "path": f.path,
            "old_path": f.old_path if f.is_renamed else None,
            "status": _status(f),
            "language": f.language,
            "lines_added": len(f.added_lines),
            "lines_removed": len(f.removed_lines),
            "sensitive": bool(SENSITIVE_PATH.search(f.path)),
            "generated": f.is_generated,
            "legacy_language": f.language in LEGACY_LANGUAGES,
        })
        if include_lines:
            total = sum(len(h.lines) for h in f.hunks)
            hunks, used = ([], 0) if (f.is_generated or f.is_binary) else _view_hunks(f, budget)
            budget -= used
            per_file[-1]["hunks"] = hunks
            per_file[-1]["lines_truncated"] = total - used   # lines not included (all, if generated)
    added = sum(p["lines_added"] for p in per_file)
    removed = sum(p["lines_removed"] for p in per_file)
    languages = Counter()
    for p in per_file:
        if not p["generated"]:
            languages[p["language"]] += p["lines_added"] + p["lines_removed"]
    return {
        "files_changed": len(per_file),
        "lines_added": added,
        "lines_removed": removed,
        "total_lines_changed": added + removed,
        "languages": dict(languages.most_common()),
        "files": per_file,
    }
