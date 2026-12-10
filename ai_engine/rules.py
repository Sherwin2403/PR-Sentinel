"""Line-based rules for every language (the Python AST checks live in static_checks.py).

Each rule is data: which languages it applies to, a regex, and the message.
To add a rule, append a ``Rule(...)`` to ``RULES``; no other code changes needed.

Rules run on one added line at a time. ``target="code"`` matches against the
line with strings and comments removed (so text inside a string or comment
can't trigger it); ``target="raw"`` matches the line as written (needed when
the problem IS the string, e.g. a hardcoded password or a SQL query).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .languages import code_only

I = re.IGNORECASE

C_FAMILY = {"c", "cpp"}
CATCH_LANGS = {"java", "javascript", "typescript", "csharp", "kotlin", "php", "scala",
               "groovy", "swift", "dart", "cpp"}


@dataclass(frozen=True)
class Rule:
    id: str
    languages: frozenset | None      # None = every language, including unknown files
    pattern: re.Pattern
    severity: str
    category: str
    description: str
    suggestion: str
    target: str = "code"             # "code" or "raw"
    exclude: re.Pattern | None = None
    aggregate: bool = False          # report once per file with a count (style/legacy rules)


def rule(id, langs, pattern, severity, category, description, suggestion, *,
         target="code", flags=0, exclude=None, aggregate=False) -> Rule:
    return Rule(
        id=id,
        languages=None if langs is None else frozenset(langs),
        pattern=re.compile(pattern, flags),
        severity=severity, category=category,
        description=description, suggestion=suggestion,
        target=target,
        exclude=re.compile(exclude, I) if exclude else None,
        aggregate=aggregate,
    )


SQL_KW = r"(select\s.*\bfrom|insert\s+into|update\s+\w+\s+set|delete\s+from)"
PLACEHOLDER = r"""[:=]\s*["'](changeme|example|placeholder|your[_-]?\w*|x{3,}|\*{3,}|<[^>]*>|\$\{|%\(|\{\{|test|dummy|none|null)"""

RULES: list[Rule] = [
    # ---------------------------------------------------------------- secrets (all files)
    rule("hardcoded-secret", None, r"\bAKIA[0-9A-Z]{16}\b", "critical", "security",
         "An AWS access key ID is committed in source code.",
         "Revoke the key now and load credentials from the environment.", target="raw"),
    rule("hardcoded-secret", None, r"-----BEGIN (RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----",
         "critical", "security", "A private key is committed in source code.",
         "Remove it, rotate the key, and load it from a secrets store.", target="raw"),
    rule("hardcoded-secret", None,
         r"""["']?\b\w*(password|passwd|pwd|secret|api[_-]?key|access[_-]?key|auth[_-]?token|private[_-]?key|client[_-]?secret)\w*["']?\s*[:=]\s*["'][^"'\s]{4,}["']""",
         "high", "security", "A credential appears to be hardcoded in source code.",
         "Load the value from an environment variable or a secrets manager.",
         target="raw", flags=I, exclude=PLACEHOLDER),

    # ---------------------------------------------------------------- code execution
    rule("eval-exec", {"python", "javascript", "typescript", "php", "ruby", "perl"},
         r"(?<![\w.$])eval\s*\(", "high", "security",
         "`eval()` executes arbitrary code; with user input this is code injection.",
         "Parse the data explicitly (JSON parser, a lookup table) instead of evaluating it."),
    rule("eval-exec", {"javascript", "typescript"}, r"\bnew\s+Function\s*\(", "high", "security",
         "`new Function(...)` compiles a string into code, like eval.",
         "Avoid building code from strings; use a function or lookup table."),
    rule("eval-exec", {"vb"}, r"(?<![.\w])(Execute|ExecuteGlobal|Eval)\s*\(", "high", "security",
         "VBScript `Execute`/`Eval` runs a string as code.",
         "Avoid executing strings; call the logic directly.", flags=I),
    rule("eval-exec", {"shell"}, r"(^|[;&|]\s*)eval\s+", "high", "security",
         "`eval` in shell re-parses its arguments as commands.",
         "Avoid eval; use arrays or case statements instead."),
    rule("eval-exec", {"powershell"}, r"\b(Invoke-Expression|iex)\b", "high", "security",
         "`Invoke-Expression` runs a string as PowerShell code.",
         "Call the command directly with parameters instead.", flags=I),

    # ---------------------------------------------------------------- command injection
    rule("shell-injection", {"java", "kotlin", "scala", "groovy"},
         r"Runtime\.getRuntime\(\)\.exec\s*\(", "high", "security",
         "`Runtime.exec` runs an OS command; with user input this is command injection.",
         "Use ProcessBuilder with a fixed argument list and validate inputs."),
    rule("shell-injection", {"javascript", "typescript"},
         r"""\bexec(Sync)?\s*\(\s*(`[^`]*\$\{|[^,)]*\+)""", "high", "security",
         "A shell command is built from a template or concatenation (command injection).",
         "Use `execFile`/`spawn` with an argument array.", target="raw"),
    rule("shell-injection", {"php"},
         r"\b(system|exec|shell_exec|passthru|popen|proc_open)\s*\([^)]*\$", "high", "security",
         "A shell command includes a PHP variable (command injection).",
         "Use `escapeshellarg()` on every argument, or avoid the shell.", target="raw"),
    rule("shell-injection", {"ruby"}, r"""(\b(system|exec|spawn)\s*\(?\s*["'].*#\{|`[^`]*#\{|%x[({].*#\{)""",
         "high", "security", "A shell command interpolates a Ruby value (command injection).",
         "Pass arguments separately: `system('cmd', arg)`.", target="raw"),
    rule("shell-injection", {"perl"}, r"""(\b(system|exec)\b\s*\(?[^;]*\$|`[^`]*\$)""", "high", "security",
         "A shell command interpolates a Perl variable (command injection).",
         "Use the list form `system($cmd, @args)`.", target="raw"),
    rule("shell-injection", {"go"}, r"""exec\.Command(Context)?\s*\([^)]*"(sh|bash|cmd|cmd\.exe|powershell)"\s*,""",
         "high", "security", "A command is run through a shell, allowing command injection.",
         "Call the program directly with separate arguments.", target="raw"),
    rule("shell-injection", C_FAMILY | {"php"}, r"\bsystem\s*\(\s*[A-Za-z_$]", "high", "security",
         "`system()` runs a command built from a variable (command injection).",
         "Use an exec-family call with a fixed argument list."),
    rule("shell-injection", {"csharp"}, r"Process\.Start\s*\([^)]*\+", "medium", "security",
         "A process is started with a concatenated command line.",
         "Use ProcessStartInfo with ArgumentList and validate inputs.", target="raw"),

    # ---------------------------------------------------------------- SQL injection
    rule("sql-injection", None,
         r"""("[^"]*\b""" + SQL_KW + r"""\b[^"]*"|'[^']*\b""" + SQL_KW + r"""\b[^']*')"""
         r"""\s*(\+\s*[\w$(]|\.\s*\$|&\s*\w|%\s*[\w(]|\.format\()""",
         "critical", "security", "SQL query is built by string concatenation, enabling SQL injection.",
         "Use parameterised queries / prepared statements.", target="raw", flags=I),
    rule("sql-injection", None,
         r"""(\bf|\$)["'][^"']*\b""" + SQL_KW + r"""\b[^"']*\{"""      # Python f"..." / C# $"..."
         r"""|`[^`]*\b""" + SQL_KW + r"""\b[^`]*\$\{"""                # JS `... ${x}`
         r"""|"[^"]*\b""" + SQL_KW + r"""\b[^"]*(#\{|\$[a-z_])""",      # Ruby "#{x}", PHP/Perl "$x"
         "critical", "security", "SQL query interpolates a variable into the query string, enabling SQL injection.",
         "Use parameterised queries / prepared statements.", target="raw", flags=I),
    rule("sql-injection", {"php"}, r"\b(mysql|mysqli|pg)_query\s*\([^;]*\$", "critical", "security",
         "A database query includes a PHP variable directly (SQL injection).",
         "Use PDO/mysqli prepared statements with bound parameters.", target="raw"),

    # ---------------------------------------------------------------- XSS / web
    rule("xss", {"javascript", "typescript"}, r"\.(innerHTML|outerHTML)\s*\+?=\s*(?!\s*\"\"\s*;?\s*$)",
         "high", "security", "Assigning to innerHTML/outerHTML renders HTML; with user input this is XSS.",
         "Use `textContent`, or sanitise with a library such as DOMPurify."),
    rule("xss", {"javascript", "typescript"}, r"\bdocument\.write(ln)?\s*\(", "medium", "security",
         "`document.write` injects raw HTML into the page.", "Build DOM nodes or use textContent."),
    rule("xss", {"javascript", "typescript"}, r"dangerouslySetInnerHTML", "medium", "security",
         "`dangerouslySetInnerHTML` bypasses React's XSS protection.",
         "Render text normally, or sanitise the HTML first."),
    rule("xss", {"php"}, r"\b(echo|print)\b[^;]*\$_(GET|POST|REQUEST|COOKIE)", "high", "security",
         "Request input is echoed into the page without escaping (XSS).",
         "Escape output with `htmlspecialchars($value, ENT_QUOTES)`.", target="raw"),
    rule("xss", {"vb"}, r"Response\.Write\s*\(?\s*Request", "high", "security",
         "Request input is written to the response without encoding (XSS).",
         "Use `Server.HTMLEncode(...)` on the value.", target="raw", flags=I),
    rule("file-inclusion", {"php"}, r"\b(include|require)(_once)?\b\s*\(?\s*[^;]*\$_(GET|POST|REQUEST|COOKIE)",
         "critical", "security", "A file is included based on request input (remote/local file inclusion).",
         "Map allowed values to fixed file paths instead.", target="raw"),

    # ---------------------------------------------------------------- TLS
    rule("tls-verify-disabled", {"javascript", "typescript"}, r"rejectUnauthorized\s*:\s*false",
         "medium", "security", "TLS certificate checks are disabled.", "Keep verification on."),
    rule("tls-verify-disabled", {"go"}, r"InsecureSkipVerify\s*:\s*true", "medium", "security",
         "TLS certificate checks are disabled.", "Keep verification on; add the CA to the pool instead."),
    rule("tls-verify-disabled", {"php"}, r"CURLOPT_SSL_VERIFY(PEER|HOST)\s*,\s*(false|0)\b", "medium", "security",
         "TLS certificate checks are disabled for cURL.", "Keep verification on.", flags=I),
    rule("tls-verify-disabled", {"python"}, r"\bverify\s*=\s*False\b", "medium", "security",
         "TLS certificate verification is disabled (`verify=False`).", "Keep verification on."),

    # ---------------------------------------------------------------- C / C++ memory safety
    rule("unsafe-c-function", C_FAMILY, r"\bgets\s*\(", "critical", "security",
         "`gets()` cannot limit input length and always risks a buffer overflow (removed in C11).",
         "Use `fgets(buf, sizeof buf, stdin)`."),
    rule("unsafe-c-function", C_FAMILY, r"\b(strcpy|strcat|sprintf|vsprintf)\s*\(", "high", "security",
         "This function does no bounds checking and can overflow the destination buffer.",
         "Use `snprintf`, `strncpy`/`strlcpy` or `strncat` with the buffer size."),
    rule("unsafe-c-function", C_FAMILY, r"""\bscanf\s*\(\s*"[^"]*%s""", "high", "security",
         "`scanf(\"%s\")` has no length limit and can overflow the buffer.",
         "Give a width, e.g. `%63s` for a 64-byte buffer, or use fgets.", target="raw"),
    rule("format-string", C_FAMILY, r"\b(printf|syslog)\s*\(\s*[a-z_]\w*\s*\)", "high", "security",
         "A variable is used as the format string; `%` in it can read or write memory.",
         "Use a literal format: `printf(\"%s\", value)`."),

    # ---------------------------------------------------------------- error handling
    rule("empty-catch", CATCH_LANGS, r"\bcatch\b[^{]*\{\s*\}", "medium", "maintainability",
         "Exception is caught and ignored (empty catch block), so failures go unnoticed.",
         "Log or handle the exception, or let it propagate."),
    rule("on-error-resume-next", {"vb"}, r"\bOn\s+Error\s+Resume\s+Next\b", "medium", "maintainability",
         "`On Error Resume Next` silently ignores every error after it.",
         "Use `On Error GoTo <handler>` and handle or log errors.", flags=I),
    rule("ignored-error", {"go"}, r"(,\s*_\s*:?=\s*[\w.]+\(|^\s*_\s*=\s*[\w.]+\()", "low", "bug",
         "A returned value (possibly an error) is discarded with `_`.",
         "Check the error: `if err != nil { ... }`.", aggregate=True),
    rule("print-stack-trace", {"java", "kotlin"}, r"\.printStackTrace\s*\(\s*\)", "low", "maintainability",
         "`printStackTrace()` writes to stderr instead of the application's logs.",
         "Use the project's logger.", aggregate=True),
    rule("panic-on-error", {"rust"}, r"\.unwrap\(\)", "low", "maintainability",
         "`.unwrap()` panics (crashes) if the value is an error or None.",
         "Handle the error with `?`, `match` or `unwrap_or`.", aggregate=True),
    rule("null-assertion", {"kotlin"}, r"!!", "low", "bug",
         "`!!` throws NullPointerException if the value is null.",
         "Use `?.`, `?:` or an explicit null check.", aggregate=True),
    rule("async-void", {"csharp"}, r"\basync\s+void\b", "medium", "bug",
         "`async void` methods can't be awaited and their exceptions crash the process.",
         "Return `Task` instead (except for event handlers)."),

    # ---------------------------------------------------------------- correctness
    rule("string-reference-compare", {"java"}, r"""(==|!=)\s*"[^"]*"|"[^"]*"\s*(==|!=)""", "medium", "bug",
         "Strings are compared with `==`, which compares object references, not text.",
         "Use `.equals(...)` (or `Objects.equals(a, b)`).", target="raw"),

    # ---------------------------------------------------------------- shell scripts
    rule("dangerous-rm", {"shell"}, r"""\brm\s+-\w*[rR]\w*\s+["']?\$\{?\w+\}?""", "high", "bug",
         "`rm -r` on a variable: if it is empty or unset this can delete the wrong tree (even /).",
         "Use `${VAR:?}` so the script stops when VAR is empty, and quote it.", target="raw"),
    rule("curl-pipe-shell", {"shell", "dockerfile", "make"}, r"\b(curl|wget)\b[^|]*\|\s*(sudo\s+)?(ba|z)?sh\b",
         "high", "security", "A remote script is downloaded and executed without verification.",
         "Download, verify a checksum/signature, then run it.", target="raw"),
    rule("world-writable", {"shell", "dockerfile", "make"}, r"\bchmod\s+(-R\s+)?0?777\b", "medium", "security",
         "`chmod 777` makes files writable by every user.", "Grant only the permissions needed (e.g. 755/644)."),

    # ---------------------------------------------------------------- SQL files
    rule("unbounded-delete", {"sql"}, r"^\s*delete\s+from\s+[\w.\[\]\"`]+\s*;?\s*$", "high", "bug",
         "DELETE without a WHERE clause removes every row in the table.",
         "Add a WHERE clause (and run it in a transaction).", flags=I),
    rule("unbounded-update", {"sql"}, r"^\s*update\s+[\w.\[\]\"`]+\s+set\b(?!.*\bwhere\b).*;\s*$", "high", "bug",
         "UPDATE without a WHERE clause changes every row in the table.",
         "Add a WHERE clause (and run it in a transaction).", flags=I),
    rule("destructive-sql", {"sql"}, r"\b(drop\s+(table|database|schema)|truncate\s+table)\b", "medium", "bug",
         "Destructive statement: data is permanently removed.",
         "Make sure this is intended and a backup/migration rollback exists.", flags=I),
    rule("excessive-grant", {"sql"}, r"\bgrant\s+all\b", "medium", "security",
         "GRANT ALL gives far more permissions than an application usually needs.",
         "Grant only the specific privileges required.", flags=I),

    # ---------------------------------------------------------------- legacy code
    rule("python2-syntax", {"python"},
         r"""(^\s*print\s+[^\s(=]|^\s*exec\s+["'\w]|\bexcept\s+[\w.]+\s*,\s*\w+\s*:|<>|^\s*raise\s+\w+\s*,|\b0[0-7]+\b(?![.eExX]))""",
         "medium", "maintainability",
         "Python 2-only syntax: this code will not run on Python 3 (Python 2 reached end of life in 2020).",
         "Port to Python 3 (e.g. `print(...)`, `except E as e:`, `!=`, `0o777`).", aggregate=True),
    rule("python2-api", {"python"},
         r"(\.has_key\(|\.iter(items|keys|values)\(\)|\bxrange\(|\braw_input\(|\bunicode\(|\bbasestring\b|\burllib2\b)",
         "medium", "maintainability",
         "Python 2-only API that does not exist in Python 3.",
         "Use the Python 3 equivalent (`in`, `.items()`, `range`, `input`, `str`, `urllib.request`).",
         aggregate=True),
    rule("deprecated-api", {"php"}, r"\b(mysql_\w+|ereg\w*|split|create_function)\s*\(", "medium", "maintainability",
         "Function removed in modern PHP (PHP 7/8); this code breaks on upgrade.",
         "Use PDO/mysqli, preg_* functions, or closures.", aggregate=True),
    rule("cobol-alter", {"cobol"}, r"\bALTER\b.+\bTO\b", "medium", "maintainability",
         "`ALTER` changes where a GO TO jumps at runtime, making control flow very hard to follow.",
         "Replace with PERFORM and explicit conditions.", flags=I),
    rule("goto", {"cobol", "fortran", "vb", "c", "cpp", "pascal"}, r"\bGO\s*TO\b", "low", "maintainability",
         "GO TO makes control flow hard to follow and change safely.",
         "Use structured loops/PERFORM/subroutines.", flags=I, aggregate=True,
         exclude=r"On\s+Error\s+GoTo"),
    rule("perl-two-arg-open", {"perl"}, r"""\bopen\s*\(?\s*\w+\s*,\s*["'][<>+|]*\s*\$""", "medium", "security",
         "Two-argument `open` treats special characters in the filename as modes or commands.",
         "Use three-argument open: `open(my $fh, '<', $file)`.", target="raw"),
]


def rules_for(language: str) -> list[Rule]:
    return [r for r in RULES if r.languages is None or language in r.languages]


# ---------------------------------------------------------------------------
# Division by zero for languages without an AST check
# ---------------------------------------------------------------------------

DIVISION_LANGS = {"python", "javascript", "typescript", "java", "kotlin", "scala", "groovy", "c",
                  "cpp", "csharp", "go", "rust", "swift", "php", "ruby", "dart", "fortran", "vb",
                  "pascal", "lua", "r"}
DIVISION = re.compile(r"[\w\)\]]\s*(?://|/|%)\s*(\$?[A-Za-z_][\w\.!]*(?:\([^()]*\))?)")  # `!` for VB rs!Field
COBOL_DIVISION = re.compile(
    r"\bDIVIDE\s+([\w-]+)\s+INTO\s+[\w-]+|\bDIVIDE\s+[\w-]+\s+BY\s+([\w-]+)|/\s*([A-Za-z][\w-]*)", I)
REGEX_LITERAL_LANGS = {"javascript", "typescript", "ruby", "perl"}
REGEX_LITERAL = re.compile(
    r"(?:(?<=[=(,:!&|?{};\[~])|(?<=\breturn)|(?<=\btypeof)|(?<=\bsplit)|(?<=^))\s*/(?![/*\s])(?:\\.|[^/\n])+/[a-z]*")
GUARD_WORDS = re.compile(
    r"\b(if|while|assert|guard|require|unless|catch|except|when|ON\s+SIZE\s+ERROR)\b|\?", I)
SHORT_CIRCUIT = re.compile(r"\band\b|&&|\bAndAlso\b", I)
DIVISOR_FUNCS = {"len", "size", "count", "length", "strlen", "sizeof", "min", "max", "abs",
                 "float", "int", "double", "math", "self", "this"}
ZERO_WORDS = re.compile(r"(\b0\b|\bZEROE?S?\b|\bnull\b|\bnil\b|\bNone\b|>\s*\d|len|size|length|empty|SIZE\s+ERROR)", I)


def _division_findings(language: str, lines: list[str], idx: int) -> list[dict]:
    code = code_only(lines[idx], language)
    if language == "cobol":
        matches = [(m.start(), next(g for g in m.groups() if g)) for m in COBOL_DIVISION.finditer(code)]
    else:
        if language in REGEX_LITERAL_LANGS:  # `/.../flags` is a regex, not a division
            code = REGEX_LITERAL.sub('""', code)
        matches = [(m.start(), m.group(1)) for m in DIVISION.finditer(code)]

    for pos, divisor in matches:
        divisor = divisor.rstrip("!")      # `b!==c` / Kotlin `b!!`: keep only the name
        if re.fullmatch(r"[\d.]+", divisor):
            continue
        # Every variable in the divisor counts: `/ min(len(a), len(b))` is guarded by a check on a or b.
        names = [n for n in re.findall(r"[A-Za-z_][\w-]*", divisor.lstrip("$")) if n.lower() not in DIVISOR_FUNCS]
        names = names or [divisor]
        name_re = re.compile("|".join(rf"(?<![\w-]){re.escape(n)}(?![\w-])" for n in names), I)

        # A guard must mention the divisor: before the division on this line
        # (e.g. `b != 0 ? a / b : 0`), or on one of the previous lines.
        prefix = code[:pos]
        window = [code_only(l, language) for l in lines[max(0, idx - 15):idx]]
        guarded = any(GUARD_WORDS.search(w) and name_re.search(w) for w in window) or bool(
            # same line, before the division: `b != 0 ? a / b`, `b and a / b`, `b && a / b`
            (GUARD_WORDS.search(prefix) or SHORT_CIRCUIT.search(prefix)) and name_re.search(prefix))
        if language == "cobol" and not guarded:
            guarded = _cobol_statement_has_size_error(language, lines, idx)
        if guarded:
            continue
        soft = language in ("javascript", "typescript")
        return [dict(
            rule="unguarded-division", severity="medium" if soft else "high", category="bug",
            description=(
                f"Possible division by zero: `{divisor}` is used as a divisor with no visible check "
                f"that it is non-zero" +
                (" (yields Infinity/NaN in JavaScript)." if soft else
                 " (add ON SIZE ERROR or test for ZERO first)." if language == "cobol" else ".")
            ),
            suggestion=(f"Check that `{divisor}` is not zero before dividing"
                        + (", or add an ON SIZE ERROR clause." if language == "cobol" else ".")),
        )]
    return []


def _cobol_statement_has_size_error(language: str, lines: list[str], idx: int) -> bool:
    """COBOL puts ON SIZE ERROR after the statement, which ends at a period."""
    for line in lines[idx:idx + 6]:
        code = code_only(line, language)
        if re.search(r"ON\s+SIZE\s+ERROR", code, I):
            return True
        if code.rstrip().endswith("."):
            return False
    return False


def _empty_catch_multiline(language: str, lines: list[str], idx: int) -> list[dict]:
    """`catch (E e) {` on one line and `}` on the next."""
    if language not in CATCH_LANGS:
        return []
    code = code_only(lines[idx], language).rstrip()
    if re.search(r"\bcatch\b[^{]*\{$", code) and idx + 1 < len(lines) \
            and code_only(lines[idx + 1], language).strip() == "}":
        return [dict(
            rule="empty-catch", severity="medium", category="maintainability",
            description="Exception is caught and ignored (empty catch block), so failures go unnoticed.",
            suggestion="Log or handle the exception, or let it propagate.",
        )]
    return []


def line_findings(language: str, lines: list[str], idx: int, check_division: bool = True) -> list[dict]:
    """Findings for line ``idx`` of ``lines`` (the new-side lines of one hunk)."""
    raw = lines[idx]
    code = code_only(raw, language)
    found: list[dict] = []

    for r in rules_for(language):
        text = raw if r.target == "raw" else code
        if not text.strip() or not r.pattern.search(text):
            continue
        if r.exclude and r.exclude.search(raw):
            continue
        found.append(dict(rule=r.id, severity=r.severity, category=r.category,
                          description=r.description, suggestion=r.suggestion,
                          _aggregate=r.aggregate))

    if check_division and language in DIVISION_LANGS | {"cobol"}:
        found += _division_findings(language, lines, idx)
    found += _empty_catch_multiline(language, lines, idx)
    return found
