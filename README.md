# PR Sentinel
Intelligent Pull Request Analytical Agent


## AI engine (`ai_engine/`)

Reviews a git diff and returns its **risk**, **how much it changes**, a plain-English
**explanation**, and a list of **issues** with file, line, evidence and a suggested fix.

### How it works

```
diff -> parse_diff -> static checks -> local LLM (Ollama) -> merge + grounding -> risk score
```

| Stage | File | Why |
|---|---|---|
| Diff parsing | `diff_parser.py` | Finds added lines with real line numbers, plus size stats |
| Static checks | `static_checks.py` | Deterministic safety net: unguarded division, SQL/shell injection, `eval`, hardcoded secrets, swallowed exceptions, mutable defaults... (AST for Python, patterns for other languages) |
| LLM review | `prompts.py`, `model.py` | Checklist prompt + line-numbered diff; the model reasons first (`analysis` field) and then lists issues; a second short call explains the change |
| Grounding | `reviewer.py` | Drops AI findings that point at unchanged code or claim a bug the line can't have; AI-only findings are capped at `medium` for small models |
| Risk score | `risk.py` | 0-100 score from issue severity, change size and sensitive paths, with reasons |

Each issue's `source` says who found it: `static`, `ai`, or `static+ai` (both agree).
If Ollama is down, the review still completes with static findings and `ai.status = "unavailable"`.

### Run it

```powershell
ollama pull qwen2.5-coder:1.5b-instruct
python -m venv .venv; .venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python demo.py                     # zero-division example
.venv\Scripts\python demo.py --all               # every diff in samples/
git diff main | .venv\Scripts\python demo.py -   # review your own changes
.venv\Scripts\python -m pytest                   # tests (no Ollama needed)
```

```python
from ai_engine import review_code
result = review_code(diff_text)          # dict: summary, risk_level, risk_score,
                                         # risk_factors, changes, issues, ai
```

### Configuration

| Env var | Default | |
|---|---|---|
| `PR_SENTINEL_MODEL` | `qwen2.5-coder:1.5b-instruct` | Any Ollama model, e.g. `qwen2.5-coder:7b` for better explanations |
| `OLLAMA_HOST` | `http://localhost:11434` | |
| `PR_SENTINEL_TIMEOUT` | `120` | Seconds |
| `PR_SENTINEL_TRUST_AI` | `0` | Set to `1` with a larger model to stop capping AI-only findings at `medium` |
