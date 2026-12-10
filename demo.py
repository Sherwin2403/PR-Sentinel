"""PR Sentinel demo / command-line tool.

    python demo.py                                  # the zero-division example
    python demo.py samples/security_issues.diff     # any git, SVN or plain diff -u file
    python demo.py --all                            # every diff in samples/
    git diff main | python demo.py -                # review your own changes
    python demo.py --git C:/legacy-app main..fix    # diff straight from any local git repo
    python demo.py --scan C:/legacy-app             # baseline scan of a whole codebase
    python demo.py --lang payroll.cbl code.txt      # plain source code, with its file name
    python demo.py --no-ai ...                      # static analysis only (no Ollama)
    python demo.py --json ...                       # raw JSON output
"""

import argparse
import json
import sys
from pathlib import Path

from ai_engine.reviewer import review_code, scan_path
from ai_engine.sources import decode_any, git_diff, read_text_any

DEFAULT_DIFF = """
diff --git a/calculator.py b/calculator.py
--- a/calculator.py
+++ b/calculator.py
@@ -0,0 +1,2 @@
+def divide(a, b):
+    return a / b
"""

MAX_ISSUES_SHOWN = 25


def print_report(name: str, result: dict) -> None:
    c = result["changes"]
    print("=" * 72)
    print(f"PR Sentinel report: {name}")
    print("=" * 72)
    print(f"Risk:     {result['risk_level'].upper()}  (score {result['risk_score']}/100)")
    for f in result["risk_factors"]:
        print(f"          - {f}")
    verb = "scanned" if c.get("mode") == "scan" else "changed"
    print(f"Changes:  {c['files_changed']} file(s) {verb}, +{c['lines_added']} / -{c['lines_removed']} lines")
    if c.get("languages"):
        print("          languages: " + ", ".join(f"{k} ({v} lines)" for k, v in c["languages"].items()))
    for f in c["files"][:15]:
        tags = [f["status"], f["language"]] + (["legacy"] if f.get("legacy_language") else []) \
            + (["generated, skipped"] if f.get("generated") else [])
        print(f"          - {f['path']} [{', '.join(tags)}] +{f['lines_added']} -{f['lines_removed']}")
    if len(c["files"]) > 15:
        print(f"          - ... and {len(c['files']) - 15} more files")
    print(f"Summary:  {result['summary']}")
    ai = result["ai"]
    print(f"AI:       {ai['model']} -> {ai['status']}"
          + (f" in {ai['latency_ms'] / 1000:.1f}s" if ai.get("latency_ms") is not None else "")
          + (f" ({ai['detail']})" if ai.get("detail") else ""))
    print(f"Issues:   {len(result['issues'])}")
    for i, issue in enumerate(result["issues"][:MAX_ISSUES_SHOWN], 1):
        loc = f"{issue['file']}:{issue['line']}" if issue.get("line") else issue.get("file") or ""
        print(f"\n  {i}. [{issue['severity'].upper()}] {issue['category']} at {loc}  (found by: {issue['source']})")
        print(f"     {issue['description']}")
        print(f"     code: {issue['evidence']}")
        print(f"     fix:  {issue['suggestion']}")
    if len(result["issues"]) > MAX_ISSUES_SHOWN:
        print(f"\n  ... and {len(result['issues']) - MAX_ISSUES_SHOWN} more (use --json for all)")
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a PR Sentinel review.")
    parser.add_argument("diff", nargs="?", help="diff file to review, or '-' for stdin")
    parser.add_argument("--all", action="store_true", help="review every diff in samples/")
    parser.add_argument("--git", nargs="+", metavar=("REPO", "RANGE"),
                        help="review `git diff RANGE` in a local repo (default range HEAD~1..HEAD)")
    parser.add_argument("--scan", metavar="DIR", help="baseline scan of every source file in DIR")
    parser.add_argument("--lang", metavar="FILENAME",
                        help="the input is plain source code; FILENAME (e.g. app.cbl) sets its language")
    parser.add_argument("--no-ai", action="store_true", help="skip the LLM, static checks only")
    parser.add_argument("--json", action="store_true", help="print raw JSON")
    args = parser.parse_args()
    use_ai = not args.no_ai

    if args.scan:
        result = scan_path(args.scan, use_ai=use_ai)
        print(json.dumps(result, indent=2) if args.json else "", end="")
        if not args.json:
            print_report(f"scan of {args.scan}", result)
        return

    if args.all:
        inputs = [(p.name, read_text_any(p)) for p in sorted(Path("samples").glob("*.diff"))]
    elif args.git:
        repo = args.git[0]
        rev = args.git[1] if len(args.git) > 1 else "HEAD~1..HEAD"
        inputs = [(f"{repo} ({rev})", git_diff(repo, rev))]
    elif args.diff == "-":
        inputs = [("stdin", decode_any(sys.stdin.buffer.read())[0])]
    elif args.diff:
        inputs = [(args.diff, read_text_any(args.diff))]
    else:
        inputs = [("zero_division example", DEFAULT_DIFF)]

    for name, diff in inputs:
        result = review_code(diff, use_ai=use_ai, filename=args.lang)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print_report(name, result)


if __name__ == "__main__":
    main()
