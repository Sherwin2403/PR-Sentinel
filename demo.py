"""PR Sentinel demo.

    python demo.py                          # the zero-division example
    python demo.py samples/security_issues.diff
    python demo.py --all                    # every diff in samples/
    git diff main | python demo.py -        # review your own changes
    python demo.py --no-ai ...              # static analysis only (no Ollama)
    python demo.py --json ...               # raw JSON output
"""

import argparse
import json
import sys
from pathlib import Path

from ai_engine.reviewer import review_code

DEFAULT_DIFF = """
diff --git a/calculator.py b/calculator.py
--- a/calculator.py
+++ b/calculator.py
@@ -0,0 +1,2 @@
+def divide(a, b):
+    return a / b
"""

RISK_ICON = {"low": "LOW", "medium": "MEDIUM", "high": "HIGH"}


def print_report(name: str, result: dict) -> None:
    c = result["changes"]
    print("=" * 72)
    print(f"PR Sentinel report: {name}")
    print("=" * 72)
    print(f"Risk:     {RISK_ICON[result['risk_level']]}  (score {result['risk_score']}/100)")
    for f in result["risk_factors"]:
        print(f"          - {f}")
    print(f"Changes:  {c['files_changed']} file(s), +{c['lines_added']} / -{c['lines_removed']} lines")
    for f in c["files"]:
        print(f"          - {f['path']} [{f['status']}, {f['language']}] +{f['lines_added']} -{f['lines_removed']}")
    print(f"Summary:  {result['summary']}")
    ai = result["ai"]
    print(f"AI:       {ai['model']} -> {ai['status']}"
          + (f" in {ai['latency_ms']} ms" if ai.get("latency_ms") is not None else "")
          + (f" ({ai['detail']})" if ai.get("detail") else ""))
    print(f"Issues:   {len(result['issues'])}")
    for i, issue in enumerate(result["issues"], 1):
        loc = f"{issue['file']}:{issue['line']}" if issue.get("line") else issue.get("file") or ""
        print(f"\n  {i}. [{issue['severity'].upper()}] {issue['category']} at {loc}  (found by: {issue['source']})")
        print(f"     {issue['description']}")
        print(f"     code: {issue['evidence']}")
        print(f"     fix:  {issue['suggestion']}")
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a PR Sentinel review on a diff.")
    parser.add_argument("diff", nargs="?", help="diff file to review, or '-' for stdin")
    parser.add_argument("--all", action="store_true", help="review every diff in samples/")
    parser.add_argument("--no-ai", action="store_true", help="skip the LLM, static checks only")
    parser.add_argument("--json", action="store_true", help="print raw JSON")
    args = parser.parse_args()

    if args.all:
        inputs = [(p.name, p.read_text(encoding="utf-8")) for p in sorted(Path("samples").glob("*.diff"))]
    elif args.diff == "-":
        inputs = [("stdin", sys.stdin.read())]
    elif args.diff:
        inputs = [(args.diff, Path(args.diff).read_text(encoding="utf-8"))]
    else:
        inputs = [("zero_division example", DEFAULT_DIFF)]

    for name, diff in inputs:
        result = review_code(diff, use_ai=not args.no_ai)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print_report(name, result)


if __name__ == "__main__":
    main()
