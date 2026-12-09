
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


HUNK_PATTERN = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def analyze_security(diff: str) -> dict:
    findings = []
    new_line_number = None
    fallback_line_number = 0

    for line in diff.splitlines():
        if line.startswith("diff --git "):
            new_line_number = None
            fallback_line_number = 0
            continue

        match = HUNK_PATTERN.match(line)

        if match:
            new_line_number = int(match.group(1))
            continue

        if line.startswith("+++"):
            continue

        if line.startswith("+"):
            added_line = line[1:]

            if new_line_number is not None:
                line_number = new_line_number
                new_line_number += 1
            else:
                fallback_line_number += 1
                line_number = fallback_line_number

            for rule in SECURITY_PATTERNS:
                if rule["pattern"].search(added_line):
                    findings.append({
                        "rule": rule["name"],
                        "severity": rule["severity"],
                        "description": rule["description"],
                        "line_number": line_number,
                        "code": added_line.strip()
                    })

        elif line.startswith(" ") and new_line_number is not None:
            new_line_number += 1

    return {
        "security_issues": len(findings),
        "findings": findings
    }
