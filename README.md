# PR Sentinel
Intelligent Pull Request Analytical Agent


## Run it

You need Python 3.11+, Node.js 20+ (for the dashboard) and [Ollama](https://ollama.com/download) running locally.

```powershell
ollama pull qwen2.5-coder:14b                 # main model (~9 GB)
ollama pull qwen2.5-coder:1.5b-instruct       # optional fallback for low-memory machines (~1 GB)
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

If the 14B model isn't installed, PR Sentinel automatically falls back to the 1.5B model.

Start the API (works from the repo root or from `backend/`):

```powershell
.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --reload
```

Then open http://localhost:8000/docs and try `POST /api/v1/pull-request/analyze`
with a request body from `samples/api/`.

Start the dashboard in a second terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173, click **Analyze New PR**, and paste a diff from `samples/`.
The dashboard calls `/api/...` and Vite forwards it to the API on port 8000
(change the target with `PR_SENTINEL_API` in `frontend/.env.local`). The API also allows
browser calls from the dashboard's origin directly; add other origins with
`PR_SENTINEL_CORS_ORIGINS`. The Repository field takes `owner/repo` or a GitHub URL.

Every analysis is saved, and the dashboard's **History** page lists past reports so you can
reopen them without re-running the review. They're stored in `backend/data/history.db`
(SQLite, not committed; the newest 200 are kept). The API: `GET /api/v1/history`,
`GET /api/v1/history/{id}`, `DELETE /api/v1/history/{id}`, `DELETE /api/v1/history`.
Change the location or limit with `PR_SENTINEL_HISTORY_DB` / `PR_SENTINEL_HISTORY_LIMIT`.

Run all tests (backend + AI engine) from the repo root:

```powershell
.venv\Scripts\python -m pytest
```

Try the AI engine on its own, without the API:

```powershell
.venv\Scripts\python demo.py --all                          # every sample diff
.venv\Scripts\python demo.py samples\multi_language.diff    # Java + JavaScript + Go
git diff main | .venv\Scripts\python demo.py -              # your own changes
.venv\Scripts\python demo.py --git C:\path\to\repo main..my-branch   # any local git repo
.venv\Scripts\python demo.py --scan samples\legacy_app      # baseline scan of a whole codebase
.venv\Scripts\python demo.py --lang PAYROLL.cbl code.txt    # plain source code, language from the name
.venv\Scripts\python demo.py --no-ai ...                    # rules only, no Ollama needed
```

If Ollama isn't running, the API still answers: `ai_review.ai.status` is
`"unavailable"` and the rule-based findings are still returned.

## Project layout

| Folder | What it does |
|---|---|
| `frontend/` | React + Vite dashboard: PR form, risk, findings, changed files and dependency results |
| `backend/` | FastAPI app: `/api/v1/pull-request/analyze` takes PR details plus a diff and returns diff, impact, security and AI analysis |
| `ai_engine/` | `review_code(diff)` and `scan_path(folder)`: rule-based checks plus a local LLM; returns risk score, change stats, explanation and issues |
| `samples/` | Example diffs (Python, multi-language, legacy SVN/COBOL/VB, Python 2, C) and a small legacy codebase for scans |
| `tests/`, `backend/tests/` | Test suites (the AI engine tests don't need Ollama) |

## AI engine (`ai_engine/`)

```
diff (git / SVN / diff -u) or folder
  -> parse_diff -> static checks -> local LLM, chunked -> merge + grounding -> risk score
```

| Stage | File | Why |
|---|---|---|
| Diff parsing | `diff_parser.py` | Added lines with real line numbers, size and language stats. Handles git, SVN, plain `diff -u`, renames, binary files, CRLF |
| Languages | `languages.py` | Detects 30+ languages by extension, knows their comment/string syntax, skips generated/vendored files |
| Python checks | `static_checks.py` | AST analysis: unguarded division (understands guards and `try/except`), SQL/shell injection, `eval`, secrets, swallowed exceptions, mutable defaults |
| Rule packs | `rules.py` | Line rules for every other language (see below). Each rule is one line of data, easy to extend |
| LLM review | `prompts.py`, `model.py` | Checklist prompt with a line-numbered diff and language-specific hints; big diffs are split into chunks, riskiest first |
| Grounding | `reviewer.py` | Drops AI findings that point at unchanged code or claim a bug the line can't have; AI-only findings are capped at `medium` for models under 7B |
| Risk score | `risk.py` | 0-100 score from issue severity, change size and sensitive paths, with reasons |
| Sources | `sources.py` | Legacy encodings (Windows-1252, Latin-1), `git diff` from any local repo, codebase walking with `.prsentinelignore` |

Each issue's `source` says who found it: `static`, `ai`, or `static+ai` (both agree).

### Language coverage

Every language gets the AI review (with language-specific hints) plus these rules:

| Language | Rule-based checks |
|---|---|
| Python | AST checks above; Python 2-only syntax and APIs |
| JavaScript / TypeScript | division by zero, XSS (`innerHTML`, `document.write`), `eval`/`new Function`, command injection, SQL in template strings, empty catch, TLS disabled |
| Java / Kotlin / C# | SQL concatenation, `Runtime.exec`, strings compared with `==`, empty catch, `printStackTrace`, `!!`, `async void` |
| C / C++ | `gets`, `strcpy`/`strcat`/`sprintf`, `scanf("%s")`, format-string bugs, `system()`, division by zero |
| Go / Rust | ignored errors, shell commands, `InsecureSkipVerify`, `.unwrap()` |
| PHP / Ruby / Perl | SQL injection, XSS, file inclusion, command injection, removed PHP functions, two-argument `open` |
| SQL / shell / PowerShell | `DELETE`/`UPDATE` without `WHERE`, `DROP`, `GRANT ALL`, `rm -rf $VAR`, `curl \| sh`, `chmod 777`, `Invoke-Expression` |
| COBOL / Fortran / VB6 (legacy) | `DIVIDE`/`COMPUTE` without `ON SIZE ERROR`, `ALTER`, `GO TO`, `On Error Resume Next`, SQL built with `&` |
| All files | hardcoded passwords, API keys, AWS keys, private keys |

Findings in test and sample code are lowered to `low` severity (fixtures are full of fake secrets).
Style and legacy rules are reported once per file with a count, so a Python 2 file with 200
`print` statements gives one finding, not 200.

### Legacy codebases

* **No GitHub needed:** review SVN diffs, plain `diff -u` patches, or `--git REPO RANGE` on any local repository.
* **Baseline scan:** `demo.py --scan DIR` (or `scan_path(DIR)`) reviews existing code before any PR,
  skipping vendored, generated, binary and very large files. Add a `.prsentinelignore` file
  (one glob per line, e.g. `archive/`) to exclude more.
* **Old encodings:** files in Windows-1252 / Latin-1 are decoded instead of crashing.
* **Big PRs:** diffs are split into prompt-sized chunks; the AI reviews the riskiest parts first
  (up to `PR_SENTINEL_MAX_AI_CHUNKS`), and the rules always cover the whole change.

### Configuration

| Env var | Default | |
|---|---|---|
| `PR_SENTINEL_MODEL` | `qwen2.5-coder:14b` | Any Ollama model |
| `PR_SENTINEL_FALLBACK_MODEL` | `qwen2.5-coder:1.5b-instruct` | Used if the main model isn't installed; empty to disable |
| `OLLAMA_HOST` | `http://localhost:11434` | |
| `PR_SENTINEL_TIMEOUT` | `300` | Seconds per model call |
| `PR_SENTINEL_NUM_CTX` | `8192` | Context window (tokens) |
| `PR_SENTINEL_KEEP_ALIVE` | `30m` | How long Ollama keeps the model loaded between reviews |
| `PR_SENTINEL_MAX_AI_CHUNKS` | `4` | Max AI calls per review for big diffs |
| `PR_SENTINEL_CHUNK_CHARS` | `12000` | Size of each chunk sent to the model |
| `PR_SENTINEL_TRUST_AI` | automatic | `1`/`0` to force trusting AI-only severities (automatic: trusted for 7B+ models) |
| `PR_SENTINEL_MAX_FILE_BYTES` | `524288` | Files larger than this are skipped in scans |
| `PR_SENTINEL_GPU_LAYERS` | Ollama decides | Model layers to put on the GPU (see below) |
| `PR_SENTINEL_WARMUP` | `1` | Load the model when the API starts; `0` to skip |
| `PR_SENTINEL_CACHE_SIZE` | `64` | Reviews remembered in memory, so a repeated diff is answered instantly; `0` to disable |

### Speed

A review's time is almost all the model *writing* its answer (reading the diff takes 1–3 s).
The 14B model (~9.6 GB) is bigger than an 8 GB GPU, so part of it runs on the CPU, which is
why it writes only 7–9 tokens per second. What PR Sentinel already does about it:

- Small diffs get the review and the summary in **one** model call.
- The API loads the model **at startup**, so the first review doesn't wait ~20–40 s for it.
- Results are **cached** by diff: re-running the same PR is instant.
- The dependency check (GitHub download) runs **at the same time** as the AI review.

Tuning a machine with a smaller GPU than the model (measured on an RTX 4060 Laptop, 8 GB):

```powershell
# Smaller memory footprint for Ollama (restart Ollama after setting these)
[Environment]::SetEnvironmentVariable('OLLAMA_FLASH_ATTENTION', '1', 'User')
[Environment]::SetEnvironmentVariable('OLLAMA_KV_CACHE_TYPE', 'q8_0', 'User')
# Put more layers on the GPU than Ollama's cautious default (31 of 49 here)
[Environment]::SetEnvironmentVariable('PR_SENTINEL_GPU_LAYERS', '36', 'User')
```

| GPU layers (of 49) | Writing speed | GPU memory |
|---|---|---|
| 31 (Ollama's default) | 7.3 tokens/s | 7.2 GB |
| 35 | 8.7 tokens/s | 7.4 GB |
| **36** | **9.2 tokens/s** | 7.6 GB |
| 38 | 7.4 tokens/s (spills into shared memory) | 7.8 GB |

Too many layers is *slower*, so find the peak for your GPU. Open a new terminal after
setting these. A model that fits entirely on the GPU (e.g. `qwen2.5-coder:7b`) is several
times faster, at some cost in what the AI catches.
