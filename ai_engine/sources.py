"""Getting code into PR Sentinel from real-world (and legacy) projects.

  * ``read_text_any``  - decode files in old encodings (Windows-1252, Latin-1...)
                         instead of crashing on the first non-UTF-8 byte;
  * ``git_diff``       - take a diff straight from any local git repository,
                         no GitHub needed (works for on-prem / legacy repos);
  * ``iter_source_files`` - walk a codebase for a baseline scan, skipping
                         vendored, generated, binary and huge files, and
                         honouring a ``.prsentinelignore`` file.
"""

from __future__ import annotations

import fnmatch
import os
import subprocess
from pathlib import Path

from .languages import CONFIG_LANGUAGES, DOC_LANGUAGES, detect_language, is_generated

NON_CODE = {"unknown"} | DOC_LANGUAGES | CONFIG_LANGUAGES

ENCODINGS = ("utf-8", "utf-8-sig", "cp1252", "latin-1")   # latin-1 never fails
SKIP_DIRS = {".git", ".svn", ".hg", "node_modules", ".venv", "venv", "env", "__pycache__",
             "vendor", "third_party", "dist", "build", "target", "bin", "obj", ".idea", ".vs"}
MAX_FILE_BYTES = int(os.getenv("PR_SENTINEL_MAX_FILE_BYTES", str(512 * 1024)))


def decode_any(data: bytes) -> tuple[str, str]:
    """Return (text, encoding used)."""
    for enc in ENCODINGS:
        try:
            return data.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1"), "latin-1"  # pragma: no cover - latin-1 decodes anything


def read_text_any(path: str | Path) -> str:
    return decode_any(Path(path).read_bytes())[0]


def git_diff(repo: str | Path, revision_range: str = "HEAD~1..HEAD") -> str:
    """`git diff` for a local repository, e.g. git_diff("C:/legacy-app", "main..feature")."""
    result = subprocess.run(
        ["git", "-C", str(repo), "diff", "--no-color", "--no-ext-diff", revision_range],
        capture_output=True, check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(decode_any(result.stderr)[0].strip() or "git diff failed")
    return decode_any(result.stdout)[0]


def _ignore_patterns(root: Path) -> list[str]:
    ignore_file = root / ".prsentinelignore"
    if not ignore_file.is_file():
        return []
    patterns = []
    for line in read_text_any(ignore_file).splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            patterns.append(line.rstrip("/") + ("/*" if line.endswith("/") else ""))
    return patterns


def _is_binary(data: bytes) -> bool:
    return b"\x00" in data[:8192]


def iter_source_files(root: str | Path, max_files: int = 2000):
    """Yield (relative_path, text) for every reviewable source file under root."""
    root = Path(root).resolve()
    patterns = _ignore_patterns(root)
    count = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
        for name in sorted(filenames):
            path = Path(dirpath) / name
            rel = path.relative_to(root).as_posix()
            language = detect_language(rel)
            # Scans audit code: skip docs and config (they'd mostly add noise to a baseline).
            if language in NON_CODE or is_generated(rel, patterns):
                continue
            if any(fnmatch.fnmatch(rel, p) for p in patterns):
                continue
            try:
                if path.stat().st_size > MAX_FILE_BYTES:
                    continue
                data = path.read_bytes()
            except OSError:
                continue
            if _is_binary(data):
                continue
            yield rel, decode_any(data)[0]
            count += 1
            if count >= max_files:
                return
