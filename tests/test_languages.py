"""Multi-language rules, legacy diff formats, encodings, baseline scans and chunking.
The LLM is faked or disabled, so these run without Ollama."""

import json
from pathlib import Path

import pytest
from ollama import ResponseError

from ai_engine import model, reviewer
from ai_engine.diff_parser import diff_stats, parse_diff
from ai_engine.languages import detect_language, is_generated
from ai_engine.prompts import format_diff_for_prompt, split_into_chunks
from ai_engine.rules import line_findings
from ai_engine.sources import decode_any, iter_source_files

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def sample(name: str) -> str:
    return (SAMPLES / name).read_text(encoding="utf-8")


def rule_ids(lang, lines, idx=0):
    return [f["rule"] for f in line_findings(lang, lines, idx)]


# ------------------------------------------------------------ language detection

@pytest.mark.parametrize("path, lang", [
    ("app/main.py", "python"), ("web/App.tsx", "typescript"), ("src/Main.java", "java"),
    ("lib/util.c", "c"), ("cmd/main.go", "go"), ("PAYROLL.CBL", "cobol"), ("calc.f90", "fortran"),
    ("frmMain.frm", "vb"), ("export.pl", "perl"), ("deploy.sh", "shell"), ("Makefile", "make"),
    ("notes.txt", "text"), ("docs/README (1).md", "markdown"), ("chunks.json", "json"),
    ("deploy/values.yml", "yaml"), (".env", "dotenv"), ("web.config", "xml"), ("data.bin", "unknown"),
])
def test_detect_language(path, lang):
    assert detect_language(path) == lang


def test_generated_files_are_recognised():
    assert is_generated("web/vendor/jquery.min.js")
    assert is_generated("package-lock.json")
    assert not is_generated("src/app.js")


# ------------------------------------------------------------ rules: should flag

@pytest.mark.parametrize("lang, lines, idx, rule", [
    ("javascript", ["const avg = total / count;"], 0, "unguarded-division"),
    ("javascript", ["el.innerHTML = userInput;"], 0, "xss"),
    ("javascript", ["exec(`ls ${dir}`);"], 0, "shell-injection"),
    ("typescript", ["const q = `SELECT * FROM users WHERE id = ${id}`;"], 0, "sql-injection"),
    ("java", ['String q = "SELECT * FROM t WHERE name = \'" + name + "\'";'], 0, "sql-injection"),
    ("java", ['if (status == "ACTIVE") {'], 0, "string-reference-compare"),
    ("java", ["} catch (IOException e) {", "}"], 0, "empty-catch"),
    ("java", ["int r = total / n;"], 0, "unguarded-division"),
    ("c", ["gets(buf);"], 0, "unsafe-c-function"),
    ("c", ["strcpy(dst, src);"], 0, "unsafe-c-function"),
    ("c", ["printf(msg);"], 0, "format-string"),
    ("c", ["*ptr = a / b;"], 0, "unguarded-division"),
    ("go", ["v, _ := strconv.Atoi(s)"], 0, "ignored-error"),
    ("go", ['cmd := exec.Command("sh", "-c", userCmd)'], 0, "shell-injection"),
    ("php", ['$r = mysql_query("SELECT * FROM u WHERE id=" . $_GET["id"]);'], 0, "sql-injection"),
    ("php", ['echo $_GET["name"];'], 0, "xss"),
    ("php", ['include($_GET["page"]);'], 0, "file-inclusion"),
    ("php", ["$avg = $total / $count;"], 0, "unguarded-division"),
    ("ruby", ['db.execute("SELECT * FROM users WHERE id = #{id}")'], 0, "sql-injection"),
    ("ruby", ['system("convert #{file} out.png")'], 0, "shell-injection"),
    ("csharp", ['var cmd = new SqlCommand($"SELECT * FROM t WHERE id = {id}");'], 0, "sql-injection"),
    ("csharp", ["public async void Save()"], 0, "async-void"),
    ("rust", ["let n = s.parse::<i32>().unwrap();"], 0, "panic-on-error"),
    ("shell", ["rm -rf $BUILD_DIR/"], 0, "dangerous-rm"),
    ("shell", ["curl -sSL https://x.io/install.sh | sudo bash"], 0, "curl-pipe-shell"),
    ("sql", ["DELETE FROM customers;"], 0, "unbounded-delete"),
    ("sql", ["UPDATE accounts SET balance = 0;"], 0, "unbounded-update"),
    ("vb", ["On Error Resume Next"], 0, "on-error-resume-next"),
    ("vb", ['sql = "SELECT * FROM t WHERE id = " & id'], 0, "sql-injection"),
    ("cobol", ["           DIVIDE WS-TOTAL BY WS-COUNT GIVING WS-AVG."], 0, "unguarded-division"),
    ("cobol", ["           COMPUTE WS-AVG = WS-TOTAL / WS-COUNT."], 0, "unguarded-division"),
    ("cobol", ["           ALTER PARA-1 TO PROCEED TO PARA-3."], 0, "cobol-alter"),
    ("fortran", ["      AVG = TOTAL / N"], 0, "unguarded-division"),
    ("perl", ['system("tar -czf $archive $dir");'], 0, "shell-injection"),
    ("python", ['print "hello"'], 0, "python2-syntax"),
    ("python", ["except ValueError, e:"], 0, "python2-syntax"),
    ("python", ["if d.has_key(k):"], 0, "python2-api"),
    ("powershell", ["Invoke-Expression $cmd"], 0, "eval-exec"),
    ("unknown", ['password = "hunter2xyz"'], 0, "hardcoded-secret"),
])
def test_rule_flags(lang, lines, idx, rule):
    assert rule in rule_ids(lang, lines, idx)


# ------------------------------------------------------------ rules: look-alikes that must NOT flag

@pytest.mark.parametrize("lang, lines, idx", [
    ("javascript", ["if (/abc/.test(s)) return /x/g;"], 0),          # regex literals
    ("javascript", ["const parts = s.split(/,\\s*/);"], 0),
    ("javascript", ["const ok = n !== 0 ? total / n : 0;"], 0),       # guarded on the same line
    ("javascript", ['el.innerHTML = "";'], 0),                         # clearing is safe
    ("java", ["if (n == 0) return 0;", "int r = total / n;"], 1),     # guarded on a previous line
    ("java", [" * see path/to/file"], 0),                              # javadoc comment
    ("java", ['String q = "SELECT * FROM t WHERE id = ?";'], 0),       # parameterised
    ("c", ['printf("%s", msg);'], 0),
    ("shell", ["cd /usr/local/bin"], 0),                               # a path, not division
    ("sql", ["DELETE FROM customers WHERE id = 5;"], 0),
    ("vb", ["' avg = total / count"], 0),                              # VB comment
    ("vb", ["Set rs = conn.Execute(sql)"], 0),                         # ADO call, not VBScript Execute
    ("cobol", ["           DIVIDE WS-TOTAL BY WS-COUNT GIVING WS-AVG",
               "               ON SIZE ERROR DISPLAY 'ERR'."], 0),     # handled
    ("cobol", ["      *    COMPUTE WS-AVG = WS-TOTAL / WS-COUNT."], 0),  # comment line (column 7)
    ("fortran", ["C     AVG = TOTAL / N"], 0),                         # fixed-form comment
    ("perl", ["$x =~ s/foo/bar/g;"], 0),
    ("python", ['print("hello")'], 0),
    ("python", ['cur.execute("SELECT * FROM t WHERE id = %s", (uid,))'], 0),
    ("unknown", ['password = "changeme"'], 0),                         # placeholder
])
def test_rule_ignores_lookalikes(lang, lines, idx):
    assert rule_ids(lang, lines, idx) == []


def test_cobol_size_error_belongs_to_its_own_statement():
    lines = [
        "           DIVIDE WS-TOTAL BY WS-COUNT GIVING WS-AVG.",
        "           COMPUTE WS-RATE = WS-POOL / WS-ELIGIBLE",
        "               ON SIZE ERROR MOVE ZERO TO WS-RATE.",
    ]
    assert "unguarded-division" in rule_ids("cobol", lines, 0)
    assert "unguarded-division" not in rule_ids("cobol", lines, 1)


# ------------------------------------------------------------ Python specifics

def py_rules(code: str) -> list[str]:
    from ai_engine.static_checks import run_static_checks
    lines = code.strip("\n").splitlines()
    diff = ("diff --git a/m.py b/m.py\n--- /dev/null\n+++ b/m.py\n"
            f"@@ -0,0 +1,{len(lines)} @@\n" + "\n".join("+" + l for l in lines) + "\n")
    return [i.rule for i in run_static_checks(parse_diff(diff))]


@pytest.mark.parametrize("code", [
    "BASE = Path(__file__).parent\nout = BASE / 'data' / name",
    "def f(project_root, name):\n    return project_root / name",
    "def f(self, name):\n    return self.output_dir / name",
])
def test_pathlib_joins_are_not_division(code):
    assert "unguarded-division" not in py_rules(code)


def test_python2_file_still_gets_division_check():
    rules = py_rules('def f(total, n):\n    print "avg", total / n')
    assert "unguarded-division" in rules and "python2-syntax" in rules


def test_style_rules_are_reported_once_per_file():
    from ai_engine.static_checks import run_static_checks
    body = "\n".join(f'+    print "row {i}"' for i in range(30))
    diff = f"--- a/old.py\n+++ b/old.py\n@@ -1,0 +1,30 @@\n{body}\n"
    issues = [i for i in run_static_checks(parse_diff(diff)) if i.rule == "python2-syntax"]
    assert len(issues) == 1
    assert "30 occurrences" in issues[0].description


def test_security_findings_in_tests_are_downgraded():
    from ai_engine.static_checks import run_static_checks
    diff = 'diff --git a/tests/test_login.py b/tests/test_login.py\n--- a/tests/test_login.py\n' \
           '+++ b/tests/test_login.py\n@@ -0,0 +1 @@\n+PASSWORD = "hunter2xyz"\n'
    issue = run_static_checks(parse_diff(diff))[0]
    assert issue.severity == "low" and "test/sample" in issue.description


# ------------------------------------------------------------ legacy diff formats

def test_svn_diff():
    files = parse_diff(sample("legacy_svn_cobol_vb.diff"))
    assert [(f.path, f.language) for f in files] == [
        ("payroll/PAYCALC.cbl", "cobol"), ("legacy_ui/frmCustomer.frm", "vb")]
    assert files[0].added_lines[0].new_lineno == 43


def test_plain_diff_u_with_timestamps():
    f = parse_diff(sample("legacy_python2.diff"))[0]
    assert f.path == "reports/monthly.py"
    assert len(f.added_lines) == 8


def test_plain_multi_file_diff_without_git_headers():
    diff = ("--- a.c\t2020-01-01\n+++ a.c\t2020-01-02\n@@ -1 +1,2 @@\n x\n+y\n"
            "--- b.c\t2020-01-01\n+++ b.c\t2020-01-02\n@@ -1 +1,2 @@\n x\n+z\n")
    assert [f.path for f in parse_diff(diff)] == ["a.c", "b.c"]


def test_rename_binary_crlf_and_quoted_paths():
    diff = (
        "diff --git a/old_name.py b/new_name.py\r\nsimilarity index 90%\r\n"
        "rename from old_name.py\r\nrename to new_name.py\r\n"
        "--- a/old_name.py\r\n+++ b/new_name.py\r\n@@ -1,1 +1,2 @@\r\n x = 1\r\n+y = x / z\r\n"
        "diff --git a/logo.png b/logo.png\r\nBinary files a/logo.png and b/logo.png differ\r\n"
        'diff --git "a/my file.js" "b/my file.js"\r\n--- "a/my file.js"\r\n+++ "b/my file.js"\r\n'
        "@@ -0,0 +1 @@\r\n+let a = 1;\r\n"
    )
    stats = diff_stats(parse_diff(diff))
    by_path = {f["path"]: f for f in stats["files"]}
    assert by_path["new_name.py"]["status"] == "renamed"
    assert by_path["new_name.py"]["old_path"] == "old_name.py"
    assert by_path["logo.png"]["status"] == "binary"
    assert "my file.js" in by_path
    added = parse_diff(diff)[0].added_lines[0].content
    assert added == "y = x / z"   # no stray \r


# ------------------------------------------------------------ encodings, sources, scan

def test_decode_legacy_encodings():
    text, enc = decode_any("données été".encode("cp1252"))
    assert text == "données été" and enc == "cp1252"


def test_scan_legacy_codebase():
    result = reviewer.scan_path(SAMPLES / "legacy_app", use_ai=False)
    scanned = {f["path"] for f in result["changes"]["files"]}
    assert "web/vendor/jquery.min.js" not in scanned        # vendored
    assert "archive/old_cleanup.pl" not in scanned           # .prsentinelignore
    assert "tools/export.pl" in scanned                      # Windows-1252 file decoded
    assert result["changes"]["mode"] == "scan"
    assert set(result["changes"]["languages"]) >= {"cobol", "php", "python", "shell", "perl"}
    rules = {(i["file"], i["rule"]) for i in result["issues"]}
    assert ("billing/INVOICE.cbl", "unguarded-division") in rules
    assert ("web/search.php", "sql-injection") in rules
    assert result["summary"].startswith("Scanned 5 file(s)")


def test_iter_source_files_skips_binary(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n")
    (tmp_path / "b.py").write_bytes(b"\x00\x01binary")
    assert [p for p, _ in iter_source_files(tmp_path)] == ["a.py"]


def test_plain_code_with_filename_sets_language():
    code = "           DIVIDE WS-A BY WS-B GIVING WS-C.\n"
    result = reviewer.review_code(code, use_ai=False, filename="calc.cbl")
    assert result["changes"]["files"][0]["language"] == "cobol"
    assert result["issues"][0]["rule"] == "unguarded-division"


# ------------------------------------------------------------ samples end to end (static only)

@pytest.mark.parametrize("name, expected", [
    ("multi_language.diff", {("src/main/java/com/shop/OrderRepository.java", "sql-injection"),
                             ("web/static/cart.js", "xss"), ("cmd/importer/main.go", "unguarded-division")}),
    ("legacy_svn_cobol_vb.diff", {("payroll/PAYCALC.cbl", "unguarded-division"),
                                  ("legacy_ui/frmCustomer.frm", "on-error-resume-next")}),
    ("c_buffer_overflow.diff", {("src/login.c", "unsafe-c-function"), ("src/login.c", "format-string")}),
])
def test_samples(name, expected):
    result = reviewer.review_code(sample(name), use_ai=False)
    assert expected <= {(i["file"], i["rule"]) for i in result["issues"]}


def test_clean_complex_python_has_no_findings():
    # dataclasses, bisect, a guarded division, comprehensions: nothing to report
    result = reviewer.review_code(sample("python_clean_complex.diff"), use_ai=False)
    assert result["issues"] == [] and result["risk_level"] == "low"


# ------------------------------------------------------------ chunking big diffs

def big_diff(n_files=6, lines=300):
    parts = []
    for i in range(n_files):
        n = lines * 5 if i == 0 else lines
        body = "\n".join(f"+    total_{k} = compute_{k}(a, b)  # line {k}" for k in range(n))
        parts.append(f"diff --git a/mod{i}.py b/mod{i}.py\n--- /dev/null\n+++ b/mod{i}.py\n"
                     f"@@ -0,0 +1,{n} @@\n{body}\n")
    return "".join(parts)


def test_chunks_cover_everything_without_truncation():
    files = parse_diff(big_diff())
    chunks = split_into_chunks(files, budget=12000)
    assert len(chunks) > 1
    assert not any("truncated" in format_diff_for_prompt(c) for c in chunks)
    covered = sorted(l.new_lineno for c in chunks for f in c if f.path == "mod0.py" for l in f.added_lines)
    assert covered == list(range(1, 1501))


def test_ai_review_is_capped_and_reports_partial_coverage(monkeypatch):
    calls = []

    def fake(prompt, schema=None, seed=42, max_tokens=0):
        calls.append(prompt)
        if "issues" not in schema.get("properties", {}):
            return json.dumps({"change_summary": "Adds modules."})
        return json.dumps({"analysis": "ok", "issues": []})

    monkeypatch.setattr(model, "generate_response", fake)
    result = reviewer._review(parse_diff(big_diff()), use_ai=True, max_chunks=2)
    assert result["ai"]["status"] == "partial"
    assert result["ai"]["chunks_reviewed"] == 2 and result["ai"]["chunks_total"] > 2
    assert len(calls) == 3   # 2 review chunks + 1 summary


def test_riskiest_chunk_is_reviewed_first(monkeypatch):
    seen = []

    def fake(prompt, schema=None, seed=42, max_tokens=0):
        if "issues" in schema.get("properties", {}):
            seen.append(prompt)
        return json.dumps({"analysis": "", "issues": [], "change_summary": "x"})

    monkeypatch.setattr(model, "generate_response", fake)
    diff = big_diff(n_files=4) + (
        "diff --git a/auth/login.py b/auth/login.py\n--- /dev/null\n+++ b/auth/login.py\n"
        "@@ -0,0 +1,2 @@\n+def ratio(a, b):\n+    return a / b\n")
    reviewer._review(parse_diff(diff), use_ai=True, max_chunks=1)
    assert "auth/login.py" in seen[0]


# ------------------------------------------------------------ model fallback

def test_falls_back_to_small_model_when_main_model_missing(monkeypatch):
    used = []

    def fake_chat(model_name, prompt, schema, seed, max_tokens):
        used.append(model_name)
        if model_name == "qwen2.5-coder:14b":
            raise ResponseError("model 'qwen2.5-coder:14b' not found", 404)
        return "{}"

    monkeypatch.setattr(model, "_chat", fake_chat)
    monkeypatch.setattr(model, "_active_model", "qwen2.5-coder:14b")
    monkeypatch.setattr(model, "FALLBACK_MODEL", "qwen2.5-coder:1.5b-instruct")
    model.generate_response("hi")
    assert used == ["qwen2.5-coder:14b", "qwen2.5-coder:1.5b-instruct"]
    assert model.active_model() == "qwen2.5-coder:1.5b-instruct"


def test_model_size_parsing():
    assert model.model_size_billions("qwen2.5-coder:14b") == 14
    assert model.model_size_billions("qwen2.5-coder:1.5b-instruct") == 1.5
    assert model.model_size_billions("custom-model:latest") is None


# ------------------------------------------------------------ false alarms found in our own code

def hunk_rules(lines, start=40):
    """A hunk from the middle of a file: it doesn't parse on its own."""
    from ai_engine.static_checks import run_static_checks
    body = "\n".join("+" + l for l in lines)
    diff = (f"diff --git a/m.py b/m.py\n--- a/m.py\n+++ b/m.py\n"
            f"@@ -{start},1 +{start},{len(lines) + 1} @@\n         x = 1\n{body}\n")
    return [(i.line - start, i.rule) for i in run_static_checks(parse_diff(diff))]


def test_text_inside_docstring_is_not_code():
    rules = hunk_rules(["    Lesson: code like ``return a / b`` confuses small models.",
                        '    """', "    return total / count"])
    assert rules == [(3, "unguarded-division")]   # only the real code after the docstring


def test_one_line_raw_string_is_not_code():
    assert hunk_rules(['        PATTERN = r"""(<>|^\\s*print\\s+["\'\\w])"""']) == []


def test_short_circuit_guard():
    assert hunk_rules(["        return bool(a and b) and len(a) / min(len(a), len(b))"]) == []
    assert "unguarded-division" not in py_rules("def f(a, b):\n    return b and a / b")
    assert "unguarded-division" in py_rules("def f(a, b):\n    return a and a / b")



# ------------------------------------------------------------ speed: fewer model calls

def test_small_diff_needs_one_model_call(monkeypatch):
    calls = []

    def fake(prompt, schema=None, seed=42, max_tokens=0):
        calls.append(schema)
        return json.dumps({"analysis": "", "issues": [], "change_summary": "Adds ratio()."})

    monkeypatch.setattr(model, "generate_response", fake)
    result = reviewer.review_code(sample("zero_division.diff"))
    assert len(calls) == 1 and "change_summary" in calls[0]["properties"]
    assert result["summary"].startswith("Adds ratio().")


def test_same_diff_is_answered_from_cache(monkeypatch):
    calls = []

    def fake(prompt, schema=None, seed=42, max_tokens=0):
        calls.append(1)
        return json.dumps({"analysis": "", "issues": [], "change_summary": "x"})

    monkeypatch.setattr(model, "generate_response", fake)
    first = reviewer.review_code(sample("zero_division.diff"))
    first["issues"].clear()                      # callers can't corrupt the cache
    second = reviewer.review_code(sample("zero_division.diff"))
    assert len(calls) == 1 and second["issues"]


def test_failed_ai_result_is_not_cached(monkeypatch):
    def down(*a, **k):
        raise ConnectionError("Ollama is not running")

    monkeypatch.setattr(model, "generate_response", down)
    reviewer.review_code(sample("zero_division.diff"))
    monkeypatch.setattr(model, "generate_response",
                        lambda *a, **k: json.dumps({"analysis": "", "issues": [], "change_summary": "x"}))
    assert reviewer.review_code(sample("zero_division.diff"))["ai"]["status"] == "ok"


def test_rule_findings_are_not_requested_again_from_the_ai():
    from ai_engine.prompts import build_review_prompt
    files = parse_diff(sample("zero_division.diff"))
    prompt = build_review_prompt(files, reviewer.run_static_checks(files))
    assert "Do not list them again" in prompt


# ------------------------------------------------------------ docs, config and the diff view

def test_docs_skip_the_ai_but_still_get_rule_checks(monkeypatch):
    calls = []
    monkeypatch.setattr(model, "generate_response", lambda *a, **k: calls.append(1))
    diff = ("diff --git a/README (1).md b/README (1).md\nnew file mode 100644\n--- /dev/null\n"
            "+++ b/README (1).md\t\n@@ -0,0 +1,2 @@\n+# Setup\n+password = \"hunter2xyz\"\n")
    result = reviewer.review_code(diff)
    assert calls == [] and result["ai"]["status"] == "skipped"
    assert result["changes"]["files"][0]["path"] == "README (1).md"
    assert result["changes"]["files"][0]["language"] == "markdown"
    assert [i["rule"] for i in result["issues"]] == ["hardcoded-secret"]


def test_config_files_are_still_reviewed_by_the_ai():
    files = parse_diff("--- a/app.yml\n+++ b/app.yml\n@@ -1 +1 @@\n-debug: false\n+debug: true\n")
    assert files[0].language == "yaml" and files[0].reviewable


def test_review_returns_each_files_changed_lines_for_display():
    result = reviewer.review_code(sample("legacy_svn_cobol_vb.diff"), use_ai=False)
    vb = result["changes"]["files"][1]
    lines = vb["hunks"][0]["lines"]
    assert lines[0] == {"kind": "context", "old": 88, "new": 88, "text": "Private Sub cmdSearch_Click()"}
    assert lines[1]["kind"] == "added" and lines[1]["old"] is None and lines[1]["new"] == 89
    assert lines[-1] == {"kind": "context", "old": 89, "new": 94, "text": "End Sub"}
    assert vb["lines_truncated"] == 0


def test_removed_lines_keep_their_old_line_numbers():
    files = parse_diff("--- a/m.py\n+++ b/m.py\n@@ -10,3 +10,2 @@\n a = 1\n-b = 2\n c = 3\n")
    assert [(l.kind, l.old_lineno, l.new_lineno) for l in files[0].hunks[0].lines] == [
        ("context", 10, 10), ("removed", 11, None), ("context", 12, 11)]


def test_scans_do_not_return_line_views():
    result = reviewer.scan_path(SAMPLES / "legacy_app")
    assert all("hunks" not in f for f in result["changes"]["files"])
