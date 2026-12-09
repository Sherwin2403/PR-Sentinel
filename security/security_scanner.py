
import re
from pathlib import Path


SECRET_PATTERNS = [
    (
        "Hardcoded API key or token",
        re.compile(
            r"""(?i)(api[_-]?key|access[_-]?token|secret[_-]?key)\s*[:=]\s*['"][^'"]{8,}['"]"""
        ),
    ),
    (
        "AWS access key",
        re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    ),
    (
        "Private key",
        re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    ),
]

SECURITY_PATTERNS = [
    (
        "SQL injection risk",
        re.compile(
            r"""(?i)(execute|executemany)\s*\(\s*["'][^"']*%s"""
        ),
    ),
    (
        "Disabled TLS certificate verification",
        re.compile(r"""(?i)verify\s*=\s*False"""),
    ),
    (
        "Unsafe dynamic code execution",
        re.compile(r"\b(?:eval|exec)\s*\("),
    ),
    (
        "Shell command execution",
        re.compile(r"""(?i)subprocess\.(?:run|Popen|call)\s*\([^)]*shell\s*=\s*True"""),
    ),
]


def analyze_security(diff: str) -> dict:
    """
    Scan added lines in a unified diff for common security risks.
    This is a lightweight heuristic scanner, not a complete security audit.
    """
    findings = []
    current_file = None
    new_line_number = 0

    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:]
            continue

        if line.startswith("@@"):
            match = re.search(r"\+(\d+)(?:,\d+)?", line)
            if match:
                new_line_number = int(match.group(1))
            continue

        if line.startswith(("diff --git ", "--- ", "+++ ")):
            continue

        if line.startswith("+") and not line.startswith("+++"):
            added_line = line[1:]

            for category, pattern in SECRET_PATTERNS:
                if pattern.search(added_line):
                    findings.append({
                        "category": "secret",
                        "severity": "critical",
                        "message": category,
                        "file": current_file,
                        "line": new_line_number,
                        "evidence": added_line.strip(),
                    })

            for category, pattern in SECURITY_PATTERNS:
                if pattern.search(added_line):
                    findings.append({
                        "category": "security",
                        "severity": "high",
                        "message": category,
                        "file": current_file,
                        "line": new_line_number,
                        "evidence": added_line.strip(),
                    })

            new_line_number += 1

        elif line.startswith(" "):
            new_line_number += 1

    return {
        "findings": findings,
        "total_findings": len(findings),
        "risk_level": (
            "critical" if any(f["severity"] == "critical" for f in findings)
            else "high" if findings
            else "low"
        ),
    }
