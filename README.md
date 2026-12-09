# PR Sentinel
Intelligent Pull Request Analytical Agent


## Run it

You need Python 3.11+ and [Ollama](https://ollama.com/download) running locally.

```powershell
ollama pull qwen2.5-coder:1.5b-instruct
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

Start the API (works from the repo root or from `backend/`):

```powershell
.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --reload
```

Then open http://localhost:8000/docs and try `POST /api/v1/pull-request/analyze`
with a diff from `samples/`.

Run all tests (backend + AI engine) from the repo root:

```powershell
.venv\Scripts\python -m pytest
```

Try the AI engine on its own, without the API:

```powershell
.venv\Scripts\python demo.py --all
```

If Ollama isn't running, the API still answers: `ai_review.ai.status` is
`"unavailable"` and the rule-based findings are still returned.

## Project layout

| Folder | What it does |
|---|---|
| `backend/` | FastAPI app: `/api/v1/pull-request/analyze` takes PR details plus a diff and returns diff, impact, security and AI analysis |
| `ai_engine/` | `review_code(diff)`: rule-based checks plus a local LLM; returns risk score, change stats, explanation and issues |
| `samples/` | Example diffs for demos and tests |
| `tests/`, `backend/tests/` | Test suites (the AI engine tests don't need Ollama) |

## AI engine (`ai_engine/`)

```
diff -> parse_diff -> static checks -> local LLM (Ollama) -> merge + grounding -> risk score
```

| Stage | File | Why |
|---|---|---|
| Diff parsing | `diff_parser.py` | Finds added lines with real line numbers, plus size stats |
| Static checks | `static_checks.py` | Deterministic safety net: unguarded division, SQL/shell injection, `eval`, hardcoded secrets, swallowed exceptions, mutable defaults (AST for Python, patterns for other languages) |
| LLM review | `prompts.py`, `model.py` | Checklist prompt with a line-numbered diff; the model reasons first, then lists issues; a second short call explains the change |
| Grounding | `reviewer.py` | Drops AI findings that point at unchanged code or claim a bug the line can't have; AI-only findings are capped at `medium` for small models |
| Risk score | `risk.py` | 0-100 score from issue severity, change size and sensitive paths, with reasons |

Each issue's `source` says who found it: `static`, `ai`, or `static+ai` (both agree).

| Env var | Default | |
|---|---|---|
| `PR_SENTINEL_MODEL` | `qwen2.5-coder:1.5b-instruct` | Any Ollama model, e.g. `qwen2.5-coder:7b` |
| `OLLAMA_HOST` | `http://localhost:11434` | |
| `PR_SENTINEL_TIMEOUT` | `120` | Seconds |
| `PR_SENTINEL_TRUST_AI` | `0` | Set to `1` with a larger model to stop capping AI-only findings at `medium` |
