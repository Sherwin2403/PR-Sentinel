from app.llm import llm


SYSTEM_PROMPT = """
You are the Change Analyst Agent in PR Sentinel.

Analyze GitHub pull request code diffs.

Identify:
1. Files and functions changed.
2. The purpose of each change.
3. Changes to function inputs, outputs, and behavior.
4. Potential bugs or risky logic changes.
5. Areas that may need additional testing.

Rules:
- Base findings only on the supplied diff.
- Never invent files, functions, or code.
- Clearly distinguish confirmed changes from possible risks.
- Return concise, structured Markdown.
"""


def analyze_changes(pr_diff: str) -> str:
    if not pr_diff or not pr_diff.strip():
        raise ValueError("PR diff cannot be empty")

    response = llm.invoke([
        ("system", SYSTEM_PROMPT),
        ("human", f"Analyze this GitHub PR diff:\n\n{pr_diff}")
    ])

    return response.content
