"""Everything PR Sentinel knows about programming languages, in one place.

  * which language a file is (by extension, or by name for files like Makefile),
  * how that language writes comments and strings, so the line-based rules
    can ignore text that isn't code,
  * which files are generated or vendored and not worth reviewing,
  * what the AI reviewer should pay special attention to per language.
"""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass

EXTENSIONS = {
    # modern
    ".py": "python", ".pyw": "python", ".pyi": "python",
    ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript", ".cjs": "javascript",
    ".ts": "typescript", ".tsx": "typescript", ".mts": "typescript", ".cts": "typescript",
    ".java": "java", ".jsp": "java", ".kt": "kotlin", ".kts": "kotlin", ".scala": "scala",
    ".groovy": "groovy", ".gradle": "groovy",
    ".c": "c", ".h": "c", ".cpp": "cpp", ".cc": "cpp", ".cxx": "cpp", ".hpp": "cpp", ".hh": "cpp",
    ".cs": "csharp", ".go": "go", ".rs": "rust", ".swift": "swift",
    ".rb": "ruby", ".erb": "ruby", ".rake": "ruby",
    ".php": "php", ".phtml": "php", ".inc": "php",
    ".sql": "sql", ".sh": "shell", ".bash": "shell", ".zsh": "shell", ".ksh": "shell",
    ".ps1": "powershell", ".psm1": "powershell", ".bat": "batch", ".cmd": "batch",
    ".lua": "lua", ".r": "r", ".dart": "dart",
    # legacy
    ".cbl": "cobol", ".cob": "cobol", ".cpy": "cobol", ".ccp": "cobol",
    ".f": "fortran", ".for": "fortran", ".f77": "fortran", ".f90": "fortran", ".f95": "fortran",
    ".vb": "vb", ".bas": "vb", ".frm": "vb", ".cls": "vb", ".vbs": "vb", ".asp": "vb",
    ".pl": "perl", ".pm": "perl", ".cgi": "perl",
    ".pas": "pascal", ".dpr": "pascal",
    ".abap": "abap", ".rpgle": "rpg",
    # web markup and styles
    ".html": "html", ".htm": "html", ".css": "css", ".scss": "css", ".less": "css",
    # documentation and data: recognised so reports name them, see DOC_LANGUAGES
    ".md": "markdown", ".markdown": "markdown", ".mdx": "markdown",
    ".rst": "restructuredtext", ".txt": "text", ".csv": "csv", ".tsv": "csv",
    # configuration
    ".json": "json", ".jsonc": "json", ".yaml": "yaml", ".yml": "yaml", ".toml": "toml",
    ".xml": "xml", ".config": "xml", ".xsd": "xml", ".ini": "ini", ".cfg": "ini", ".conf": "ini",
    ".properties": "properties", ".env": "dotenv",
}

FILENAMES = {
    "makefile": "make", "dockerfile": "dockerfile", "jenkinsfile": "groovy",
    "rakefile": "ruby", "gemfile": "ruby",
    ".env": "dotenv", ".env.local": "dotenv", ".env.example": "dotenv", ".env.production": "dotenv",
    "readme": "text", "license": "text", "changelog": "text",
}

LEGACY_LANGUAGES = {"cobol", "fortran", "vb", "perl", "pascal", "abap", "rpg"}

# Prose and tabular data: the rule checks (e.g. leaked passwords) still run on them, but the
# AI review skips them: explaining a 400-line README would take the model minutes for nothing.
DOC_LANGUAGES = {"markdown", "restructuredtext", "text", "csv"}
# Configuration: reviewed by the AI (secrets, debug flags, open permissions), not scanned.
CONFIG_LANGUAGES = {"json", "yaml", "toml", "xml", "ini", "properties", "dotenv"}


def detect_language(path: str) -> str:
    name = path.replace("\\", "/").rsplit("/", 1)[-1].lower()
    if name in FILENAMES:
        return FILENAMES[name]
    for ext in sorted(EXTENSIONS, key=len, reverse=True):
        if name.endswith(ext):
            return EXTENSIONS[ext]
    return "unknown"


# ---------------------------------------------------------------------------
# Comment / string syntax, used to blank out text that isn't code
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Syntax:
    line_comments: tuple[str, ...] = ()
    quotes: str = "\"'"
    block_comments: bool = False   # /* ... */


C_LIKE = Syntax(("//",), "\"'`", True)
SYNTAX = {
    "python": Syntax(("#",)), "ruby": Syntax(("#",)), "shell": Syntax(("#",)),
    "perl": Syntax(("#",)), "r": Syntax(("#",)), "powershell": Syntax(("#",)),
    "make": Syntax(("#",)), "dockerfile": Syntax(("#",)),
    "php": Syntax(("//", "#"), "\"'", True),
    "sql": Syntax(("--",), "'\"", True), "lua": Syntax(("--",)),
    "vb": Syntax(("'",), "\""),
    "batch": Syntax(("::", "REM ", "rem ")),
    "fortran": Syntax(("!",), "'\""),
    "pascal": Syntax(("//",), "'", False),
    "abap": Syntax(("\"",), "'`"),
    "cobol": Syntax(("*>",), "\"'"),
}
for _lang in ("javascript", "typescript", "java", "kotlin", "scala", "groovy", "c", "cpp",
              "csharp", "go", "rust", "swift", "dart"):
    SYNTAX[_lang] = C_LIKE


def _string_regex(quotes: str) -> re.Pattern:
    parts = [f"{re.escape(q)}(?:\\\\.|[^{re.escape(q)}\\\\])*{re.escape(q)}" for q in quotes]
    return re.compile("|".join(parts))


_STRING_RES = {q: _string_regex(q) for q in {s.quotes for s in SYNTAX.values()} | {"\"'"}}


def code_only(line: str, language: str) -> str:
    """Return the line with string contents emptied and comments removed."""
    syntax = SYNTAX.get(language, Syntax(("#", "//")))

    if language == "cobol":  # fixed format: column 7 '*' or '/' marks a comment line
        if len(line) > 6 and line[6] in "*/":
            return ""
    if language == "fortran" and line[:1] in ("c", "C", "*"):
        return ""                      # fixed-form Fortran comment line
    if syntax.block_comments:
        stripped = line.strip()
        if stripped.startswith(("/*", "* ", "*/")) or stripped == "*":
            return ""                  # a /* ... */ or javadoc line (but not `*ptr = x;`)
        line = re.sub(r"/\*.*?\*/", " ", line)

    code = _STRING_RES[syntax.quotes].sub('""', line)
    for token in syntax.line_comments:
        idx = code.find(token)
        if idx != -1:
            code = code[:idx]
    return code


# ---------------------------------------------------------------------------
# Generated / vendored files: counted in stats, never reviewed
# ---------------------------------------------------------------------------

GENERATED_PATTERNS = [
    "*.min.js", "*.min.css", "*.map", "*.lock", "package-lock.json", "yarn.lock",
    "pnpm-lock.yaml", "poetry.lock", "Pipfile.lock", "composer.lock", "Gemfile.lock",
    "go.sum", "*_pb2.py", "*.pb.go", "*.generated.*", "*.designer.cs",
    "node_modules/*", "*/node_modules/*", "vendor/*", "*/vendor/*", "third_party/*",
    "dist/*", "build/*", "*/dist/*", "*/build/*", ".venv/*", "venv/*", "site-packages/*",
]


def is_generated(path: str, extra_patterns: list[str] | None = None) -> bool:
    p = path.replace("\\", "/")
    name = p.rsplit("/", 1)[-1]
    for pat in GENERATED_PATTERNS + (extra_patterns or []):
        if fnmatch.fnmatch(p, pat) or fnmatch.fnmatch(name, pat):
            return True
    return False


TEST_PATH = re.compile(
    r"(^|/)(tests?|spec|specs|__tests__|fixtures?|samples?|examples?|testdata|mocks?)/"
    r"|(^|/)test_[^/]*$|_test\.\w+$|\.(spec|test)\.\w+$|Tests?\.\w+$",
    re.IGNORECASE,
)


def is_test_path(path: str) -> bool:
    return bool(TEST_PATH.search(path.replace("\\", "/")))


# ---------------------------------------------------------------------------
# What the AI should look for, per language (added to the prompt)
# ---------------------------------------------------------------------------

_CONFIG_HINT = ("secrets or passwords in plain text, debug/verbose mode left on in production "
                "settings, wildcard permissions or CORS origins, TLS verification turned off.")

AI_HINTS = {
    "python": "None used without a check, mutable default arguments, bare except, "
              "Python 2-only syntax (print statement, `except E, e`), files opened without `with`.",
    "javascript": "undefined/null access, `==` instead of `===`, unhandled promise rejections or "
                  "missing `await`, XSS through innerHTML/document.write, eval/new Function.",
    "typescript": "`any` hiding type errors, non-null assertions (`!`) on values that can be null, "
                  "missing `await`, unhandled promise rejections.",
    "java": "NullPointerException, comparing strings with `==`, resources not closed "
            "(use try-with-resources), empty catch blocks, SQL built by string concatenation.",
    "kotlin": "`!!` on values that can be null, blocking calls inside coroutines.",
    "csharp": "NullReferenceException, IDisposable not disposed (use `using`), async void, "
              "SQL built by string concatenation.",
    "c": "buffer overflows (gets, strcpy, sprintf, unchecked lengths), memory leaks, "
         "use-after-free, NULL dereference after malloc, integer overflow, format strings.",
    "cpp": "buffer overflows, raw new/delete leaks (prefer smart pointers), dangling references, "
           "use-after-free, integer overflow.",
    "go": "ignored errors (`_ =` or unchecked `err`), nil pointer dereference, "
          "response bodies not closed, goroutine leaks, data races on shared maps.",
    "rust": "`.unwrap()`/`.expect()` that can panic, `unsafe` blocks, integer overflow in release builds.",
    "php": "SQL injection (string-built queries, deprecated mysql_* functions), XSS from echoing "
           "$_GET/$_POST, include/require with user input, eval.",
    "ruby": "SQL injection through string interpolation in `where`, `system`/backticks with "
            "interpolation, nil errors (NoMethodError on nil).",
    "shell": "unquoted variables, `rm -rf` on a variable that may be empty, piping curl to sh, "
             "missing `set -e`, chmod 777.",
    "sql": "UPDATE or DELETE without a WHERE clause, destructive DROP/TRUNCATE, GRANT ALL, "
           "missing indexes on new foreign keys.",
    "powershell": "Invoke-Expression on input, plaintext passwords, -ExecutionPolicy Bypass.",
    "cobol": "DIVIDE/COMPUTE without ON SIZE ERROR (division by zero, overflow), PIC clauses too "
             "small for the values moved into them (truncation), GO TO / ALTER control flow.",
    "fortran": "division by zero, array index out of bounds, implicit typing (missing IMPLICIT NONE), "
               "GOTO control flow.",
    "vb": "`On Error Resume Next` hiding errors, SQL built with `&` concatenation, "
          "Variant type confusion, objects not set to Nothing.",
    "perl": "system/exec/backticks with interpolated input, two-argument open, eval on strings, "
            "missing `use strict`.",
}

for _lang in CONFIG_LANGUAGES:
    AI_HINTS.setdefault(_lang, _CONFIG_HINT)
