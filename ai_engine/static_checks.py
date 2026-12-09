"""Deterministic checks that run on every diff, with or without the LLM.

Small local models (1.5B parameters) are fast but not reliable: the same
prompt can catch an obvious bug on one run and miss it on the next. These
rules are the safety net for well-known bug classes, so PR Sentinel never
misses something like an unguarded division. The LLM then adds explanation
and finds the issues no rule covers.

Python code is analysed with the ``ast`` module (precise, understands
guards such as ``if b == 0: raise``). Other languages, and Python snippets
that don't parse on their own, fall back to line-based patterns.
"""

from __future__ import annotations

import ast
import re
import textwrap

from .diff_parser import DiffLine, FileDiff
from .schemas import Issue

# ---------------------------------------------------------------------------
# Python (AST) checks
# ---------------------------------------------------------------------------

SECRET_NAME = re.compile(
    r"(^|_)(password|passwd|pwd|secret|api_?key|access_?key|auth_?token|"
    r"private_?key|client_?secret|token|secret_?key)$",
    re.IGNORECASE,
)
DIV_OPS = (ast.Div, ast.FloorDiv, ast.Mod)
CATCHES_ZERO_DIV = {"ZeroDivisionError", "ArithmeticError", "Exception", "BaseException"}
SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.Module)


def _parents(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    return {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}


def _src(node: ast.AST) -> str:
    try:
        return ast.unparse(node)
    except Exception:  # pragma: no cover - unparse is very forgiving
        return "<expr>"


def _is_nonzero_number(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Constant)
        and isinstance(node.value, (int, float))
        and not isinstance(node.value, bool)
        and node.value != 0
    )


def _is_zero(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Constant)
        and isinstance(node.value, (int, float))
        and not isinstance(node.value, bool)
        and node.value == 0
    )


def _divisor_keys(divisor: ast.AST) -> set[str]:
    """Expressions that, if tested anywhere before the division, count as a guard."""
    keys = {_src(divisor)}
    for sub in ast.walk(divisor):
        if isinstance(sub, (ast.Name, ast.Attribute, ast.Subscript)):
            keys.add(_src(sub))
        if isinstance(sub, ast.Call) and _src(sub.func) == "len" and sub.args:
            keys.add(_src(sub.args[0]))  # `if not items:` guards `/ len(items)`
    return keys


def _guard_exprs(scope: ast.AST, before_line: int) -> set[str]:
    tests: list[ast.AST] = []
    for node in ast.walk(scope):
        if getattr(node, "lineno", 10**9) > before_line:
            continue
        if isinstance(node, (ast.If, ast.While, ast.IfExp, ast.Assert)):
            tests.append(node.test)
        elif isinstance(node, ast.comprehension):
            tests.extend(node.ifs)
        elif isinstance(node, ast.Call) and _src(node.func) == "max":
            tests.append(node)  # max(x, 1) style clamping
    exprs: set[str] = set()
    for test in tests:
        for sub in ast.walk(test):
            exprs.add(_src(sub))
    return exprs


def _inside_zero_div_handler(node: ast.AST, parents: dict) -> bool:
    child, cur = node, parents.get(node)
    while cur is not None:
        if isinstance(cur, ast.Try) and child in cur.body:
            for handler in cur.handlers:
                if handler.type is None:
                    return True
                names = (
                    [_src(e) for e in handler.type.elts]
                    if isinstance(handler.type, ast.Tuple)
                    else [_src(handler.type)]
                )
                if CATCHES_ZERO_DIV & set(names):
                    return True
        child, cur = cur, parents.get(cur)
    return False


def _enclosing_scope(node: ast.AST, parents: dict) -> ast.AST:
    cur = parents.get(node)
    while cur is not None and not isinstance(cur, SCOPES):
        cur = parents.get(cur)
    return cur if cur is not None else node


def _python_findings(tree: ast.AST) -> list[tuple[int, dict]]:
    """Return (snippet_line, finding) pairs for one parsed snippet."""
    parents = _parents(tree)
    found: list[tuple[int, dict]] = []

    for node in ast.walk(tree):
        # ---- division / modulo by zero --------------------------------
        divisor = None
        if isinstance(node, ast.BinOp) and isinstance(node.op, DIV_OPS):
            if isinstance(node.op, ast.Mod) and isinstance(node.left, (ast.Constant, ast.JoinedStr)) \
                    and isinstance(getattr(node.left, "value", ""), str):
                continue  # "%s" % value  -> string formatting, not modulo
            divisor = node.right
        elif isinstance(node, ast.AugAssign) and isinstance(node.op, DIV_OPS):
            divisor = node.value

        if divisor is not None and not _is_nonzero_number(divisor):
            if _is_zero(divisor):
                found.append((node.lineno, dict(
                    rule="division-by-literal-zero", severity="critical", category="bug",
                    description="Division by the literal 0 always raises ZeroDivisionError.",
                    suggestion="Fix the divisor; dividing by 0 can never succeed.",
                )))
                continue
            scope = _enclosing_scope(node, parents)
            guarded = (
                _divisor_keys(divisor) & _guard_exprs(scope, node.lineno)
                or _inside_zero_div_handler(node, parents)
            )
            if not guarded:
                d = _src(divisor)
                found.append((node.lineno, dict(
                    rule="unguarded-division", severity="high", category="bug",
                    description=(
                        f"Possible division by zero: `{d}` is used as a divisor with no check "
                        f"that it is non-zero, so this raises ZeroDivisionError when `{d}` is 0."
                    ),
                    suggestion=(
                        f"Validate the divisor first, e.g. `if {d} == 0: raise ValueError(...)`, "
                        f"or catch ZeroDivisionError and handle it explicitly."
                    ),
                )))
            continue

        if not isinstance(node, ast.Call):
            # ---- hardcoded secrets in assignments -----------------------
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and isinstance(node.value, ast.Constant) \
                    and isinstance(node.value.value, str) and len(node.value.value) >= 4:
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for t in targets:
                    name = _src(t).split(".")[-1]
                    if SECRET_NAME.search(name) and not node.value.value.isupper():
                        found.append((node.lineno, dict(
                            rule="hardcoded-secret", severity="high", category="security",
                            description=f"Hardcoded credential assigned to `{name}`; it will be visible to anyone with repo access.",
                            suggestion="Load the value from an environment variable or a secrets manager.",
                        )))
            # ---- exception handling -------------------------------------
            if isinstance(node, ast.ExceptHandler):
                if node.type is None:
                    found.append((node.lineno, dict(
                        rule="bare-except", severity="low", category="maintainability",
                        description="Bare `except:` also catches KeyboardInterrupt/SystemExit and hides real errors.",
                        suggestion="Catch the specific exception types you expect.",
                    )))
                elif len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                    found.append((node.lineno, dict(
                        rule="swallowed-exception", severity="medium", category="maintainability",
                        description="Exception is silently swallowed with `pass`, so failures go unnoticed.",
                        suggestion="Log the exception or handle it explicitly.",
                    )))
            # ---- mutable default arguments ------------------------------
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for default in node.args.defaults + node.args.kw_defaults:
                    if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                        found.append((node.lineno, dict(
                            rule="mutable-default-arg", severity="medium", category="bug",
                            description=f"`{node.name}` uses a mutable default argument, which is shared between calls.",
                            suggestion="Default to None and create the list/dict inside the function.",
                        )))
            continue

        # ---- dangerous calls ----------------------------------------------
        func = _src(node.func)
        short = func.split(".")[-1]
        kwargs = {k.arg: k.value for k in node.keywords if k.arg}

        if func in ("eval", "exec"):
            found.append((node.lineno, dict(
                rule="eval-exec", severity="high", category="security",
                description=f"`{func}()` executes arbitrary code; with user input this is remote code execution.",
                suggestion="Use `ast.literal_eval`, a parser, or an explicit mapping instead.",
            )))
        elif func.startswith("subprocess.") and isinstance(kwargs.get("shell"), ast.Constant) \
                and kwargs["shell"].value is True:
            found.append((node.lineno, dict(
                rule="shell-injection", severity="high", category="security",
                description=f"`{func}(..., shell=True)` passes the command through a shell, allowing command injection.",
                suggestion="Pass the command as a list of arguments and drop `shell=True`.",
            )))
        elif func in ("os.system", "os.popen") and node.args and not isinstance(node.args[0], ast.Constant):
            found.append((node.lineno, dict(
                rule="shell-injection", severity="high", category="security",
                description=f"`{func}` runs a dynamically built shell command, allowing command injection.",
                suggestion="Use `subprocess.run([...])` with an argument list.",
            )))
        elif short in ("execute", "executemany", "raw") and node.args:
            q = node.args[0]
            dynamic = isinstance(q, ast.JoinedStr) or (
                isinstance(q, ast.BinOp) and isinstance(q.op, (ast.Add, ast.Mod))
            ) or (isinstance(q, ast.Call) and _src(q.func).endswith(".format"))
            if dynamic:
                found.append((node.lineno, dict(
                    rule="sql-injection", severity="critical", category="security",
                    description="SQL query is built with string formatting/concatenation, enabling SQL injection.",
                    suggestion="Use parameterised queries, e.g. `cursor.execute(\"... WHERE id = %s\", (user_id,))`.",
                )))
        elif func in ("pickle.load", "pickle.loads"):
            found.append((node.lineno, dict(
                rule="unsafe-deserialization", severity="medium", category="security",
                description="`pickle` can execute arbitrary code when loading untrusted data.",
                suggestion="Use JSON or another safe format for untrusted input.",
            )))
        elif func == "yaml.load" and "Loader" not in kwargs:
            found.append((node.lineno, dict(
                rule="unsafe-deserialization", severity="medium", category="security",
                description="`yaml.load` without a safe Loader can construct arbitrary objects.",
                suggestion="Use `yaml.safe_load`.",
            )))
        elif isinstance(kwargs.get("verify"), ast.Constant) and kwargs["verify"].value is False:
            found.append((node.lineno, dict(
                rule="tls-verify-disabled", severity="medium", category="security",
                description="TLS certificate verification is disabled (`verify=False`).",
                suggestion="Keep verification on; point `verify` at a CA bundle if needed.",
            )))

        for kw in node.keywords:
            if kw.arg and SECRET_NAME.search(kw.arg) and isinstance(kw.value, ast.Constant) \
                    and isinstance(kw.value.value, str) and len(kw.value.value) >= 4:
                found.append((node.lineno, dict(
                    rule="hardcoded-secret", severity="high", category="security",
                    description=f"Hardcoded credential passed as `{kw.arg}=`.",
                    suggestion="Load the value from an environment variable or a secrets manager.",
                )))
    return found


def _try_parse(lines: list[DiffLine]) -> ast.AST | None:
    code = textwrap.dedent("\n".join(l.content for l in lines))
    try:
        return ast.parse(code)
    except SyntaxError:
        return None


# ---------------------------------------------------------------------------
# Language-agnostic (line based) checks
# ---------------------------------------------------------------------------

STRING_LIT = re.compile(r"\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`")
DIVISION = re.compile(r"[\w\)\]]\s*(?://|/|%)\s*([A-Za-z_][\w\.]*(?:\([^()]*\))?)")
GUARD_WORDS = re.compile(r"\b(if|while|assert|guard|require|unless|catch|except)\b|\?")
SECRET_LITERAL = re.compile(
    r"""(?i)["']?\b\w*(password|passwd|secret|api[_-]?key|access[_-]?key|auth[_-]?token|private[_-]?key)\w*["']?\s*[:=]\s*["'][^"'\s]{4,}["']"""
)
AWS_KEY = re.compile(r"\bAKIA[0-9A-Z]{16}\b")
EVAL_CALL = re.compile(r"(?<![\w.])eval\s*\(")
SQL_CONCAT = re.compile(
    r"""["'`][^"'`]*\b(select|insert|update|delete)\b[^"'`]*["'`]?\s*(\+\s*\w|\$\{|%\s*\w|\.format\()"""
    r"""|\bf["'][^"']*\b(select|insert|update|delete)\b[^"']*\{""",
    re.IGNORECASE,
)


def _strip_comment(code: str, language: str) -> str:
    if language in ("python", "ruby", "shell"):
        return code.split("#", 1)[0]
    if language not in ("unknown", "sql"):
        return code.split("//", 1)[0]
    return code


def _line_findings(f: FileDiff, hunk_lines: list[DiffLine], idx: int, check_division: bool) -> list[dict]:
    line = hunk_lines[idx]
    raw = line.content
    found: list[dict] = []

    if AWS_KEY.search(raw):
        found.append(dict(
            rule="hardcoded-secret", severity="critical", category="security",
            description="An AWS access key ID is committed in source code.",
            suggestion="Revoke the key immediately and load credentials from the environment.",
        ))
    elif SECRET_LITERAL.search(raw):
        found.append(dict(
            rule="hardcoded-secret", severity="high", category="security",
            description="A credential appears to be hardcoded in source code.",
            suggestion="Load the value from an environment variable or a secrets manager.",
        ))

    if f.language in ("unknown",):
        return found

    code = _strip_comment(STRING_LIT.sub('""', raw), f.language)

    if f.language != "python" and EVAL_CALL.search(code):
        found.append(dict(
            rule="eval-exec", severity="high", category="security",
            description="`eval()` executes arbitrary code; with user input this is code injection.",
            suggestion="Parse the data explicitly (e.g. JSON.parse) instead of evaluating it.",
        ))
    if SQL_CONCAT.search(raw):
        found.append(dict(
            rule="sql-injection", severity="critical", category="security",
            description="SQL query appears to be built by string concatenation/interpolation.",
            suggestion="Use parameterised queries / prepared statements.",
        ))

    if check_division and f.language != "sql":
        for m in DIVISION.finditer(code):
            divisor = m.group(1)
            if re.fullmatch(r"[\d.]+", divisor):
                continue
            name = re.split(r"[\.\(\[]", divisor)[0] if not divisor.startswith(("len(", "size(")) \
                else re.sub(r"^\w+\(|\)$", "", divisor)
            window = [l.content for l in hunk_lines[max(0, idx - 15):idx + 1]]
            guarded = any(
                GUARD_WORDS.search(w) and re.search(rf"\b{re.escape(name)}\b", w) for w in window
            )
            if not guarded:
                js = f.language in ("javascript", "typescript")
                found.append(dict(
                    rule="unguarded-division",
                    severity="medium" if js else "high",
                    category="bug",
                    description=(
                        f"Possible division by zero: `{divisor}` is used as a divisor with no visible "
                        f"check that it is non-zero" + (" (yields Infinity/NaN in JS)." if js else ".")
                    ),
                    suggestion=f"Check that `{divisor}` is non-zero before dividing.",
                ))
                break
    return found


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def run_static_checks(files: list[FileDiff]) -> list[Issue]:
    issues: list[Issue] = []
    seen: set[tuple] = set()

    def add(f: FileDiff, line: DiffLine, finding: dict) -> None:
        key = (f.path, line.new_lineno, finding["rule"])
        if key in seen:
            return
        seen.add(key)
        issues.append(Issue(
            file=f.path, line=line.new_lineno, source="static",
            evidence=line.content.strip(), **finding,
        ))

    for f in files:
        if f.is_deleted:
            continue
        for hunk in f.hunks:
            new_side = [l for l in hunk.lines if l.kind != "removed"]
            covered_by_ast: set[int] = set()

            if f.language == "python":
                # Try the whole new-side hunk first, then each block of added lines.
                candidates = [new_side]
                block: list[DiffLine] = []
                for l in new_side + [DiffLine("context", "", None)]:
                    if l.kind == "added":
                        block.append(l)
                    elif block:
                        candidates.append(block)
                        block = []
                for cand in candidates:
                    if all(id(l) in covered_by_ast for l in cand if l.kind == "added"):
                        continue
                    tree = _try_parse(cand)
                    if tree is None:
                        continue
                    for snippet_line, finding in _python_findings(tree):
                        src_line = cand[snippet_line - 1]
                        if src_line.kind == "added":
                            add(f, src_line, finding)
                    covered_by_ast.update(id(l) for l in cand)

            for idx, line in enumerate(new_side):
                if line.kind != "added":
                    continue
                # Division is handled precisely by the AST pass when it parsed.
                check_div = id(line) not in covered_by_ast
                for finding in _line_findings(f, new_side, idx, check_div):
                    add(f, line, finding)
    return issues
