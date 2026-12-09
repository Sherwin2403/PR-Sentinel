
import re


SECURITY_PATTERNS = [
    {
        "name": "Hardcoded Secret",
        "pattern": re.compile(
            r"""(?i)\b(password|secret|api_key|apikey|access_token)\b\s*[:=]\s*["'][^"']+["']"""
        ),
        "severity": "high",
        "description": "Potential hardcoded credential detected."
    },
    {
        "name": "Dangerous eval Usage",
        "pattern": re.compile(r"\beval\s*\("),
        "severity": "high",
        "description": "eval() can execute untrusted input."
    },
    {
        "name": "Dangerous exec Usage",
        "pattern": re.compile(r"\bexec\s*\("),
        "severity": "high",
        "description": "exec() can execute dynamically supplied code."
    },
    {
        "name": "Possible SQL Injection",
        "pattern": re.compile(
            r"""(?i)(execute|executemany)\s*\(\s*["'][^"']*%s"""
        ),
        "severity": "high",
        "description": "Possible SQL query string interpolation detected."
    }
]


def analyze_security(diff: str) -> dict:
    findings = []

    for line_number, line in enumerate(diff.splitlines(), start=1):
        if not line.startswith("+") or line.startswith("+++"):
            continue

        added_line = line[1:]

        for rule in SECURITY_PATTERNS:
            if rule["pattern"].search(added_line):
                findings.append({
                    "rule": rule["name"],
                    "severity": rule["severity"],
                    "description": rule["description"],
                    "line_number": line_number,
                    "code": added_line.strip()
                })

    return {
        "security_issues": len(findings),
        "findings": findings
    }
