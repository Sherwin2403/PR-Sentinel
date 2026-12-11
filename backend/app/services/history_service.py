"""Analysis history: every completed PR analysis is saved in a small SQLite database
so the dashboard can list past reports and reopen them without re-running the review.

The database file defaults to backend/data/history.db; set PR_SENTINEL_HISTORY_DB to
put it elsewhere. Only the newest PR_SENTINEL_HISTORY_LIMIT reports (default 200) are kept.
"""

import json
import logging
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "history.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS analyses (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at   TEXT    NOT NULL,
    repository   TEXT    NOT NULL,
    pr_number    INTEGER NOT NULL,
    title        TEXT    NOT NULL,
    head_branch  TEXT,
    base_branch  TEXT,
    risk_level   TEXT,
    risk_score   INTEGER,
    issue_count  INTEGER,
    files_changed INTEGER,
    ai_status    TEXT,
    ai_model     TEXT,
    request_json TEXT    NOT NULL,
    result_json  TEXT    NOT NULL
)
"""

SUMMARY_COLUMNS = (
    "id", "created_at", "repository", "pr_number", "title", "head_branch", "base_branch",
    "risk_level", "risk_score", "issue_count", "files_changed", "ai_status", "ai_model",
)


def _db_path() -> Path:
    return Path(os.getenv("PR_SENTINEL_HISTORY_DB") or DEFAULT_DB)


def _limit() -> int:
    return int(os.getenv("PR_SENTINEL_HISTORY_LIMIT", "200"))


def _connect() -> sqlite3.Connection:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute(SCHEMA)
    return conn


def save_analysis(request: dict, result: dict) -> int | None:
    """Store one analysis. Returns its id, or None if it couldn't be saved
    (history is a convenience: a failure here must never fail the analysis)."""
    ai_review = result.get("ai_review") or {}
    ai = ai_review.get("ai") or {}
    row = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "repository": request.get("repository", ""),
        "pr_number": request.get("pr_number", 0),
        "title": request.get("title", ""),
        "head_branch": request.get("head_branch"),
        "base_branch": request.get("base_branch"),
        "risk_level": ai_review.get("risk_level"),
        "risk_score": ai_review.get("risk_score"),
        "issue_count": len(ai_review.get("issues") or []),
        "files_changed": (ai_review.get("changes") or {}).get("files_changed"),
        "ai_status": ai.get("status"),
        "ai_model": ai.get("model"),
        "request_json": json.dumps(request),
        "result_json": json.dumps(result),
    }
    try:
        with closing(_connect()) as conn, conn:
            cursor = conn.execute(
                f"INSERT INTO analyses ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
                tuple(row.values()),
            )
            conn.execute(
                "DELETE FROM analyses WHERE id NOT IN "
                "(SELECT id FROM analyses ORDER BY id DESC LIMIT ?)",
                (_limit(),),
            )
            return cursor.lastrowid
    except (sqlite3.Error, OSError, TypeError, ValueError):
        logger.exception("Could not save the analysis to history")
        return None


def list_analyses(limit: int = 50, offset: int = 0) -> dict:
    """Newest first, without the stored request and result (they can be large)."""
    with closing(_connect()) as conn:
        total = conn.execute("SELECT COUNT(*) FROM analyses").fetchone()[0]
        rows = conn.execute(
            f"SELECT {', '.join(SUMMARY_COLUMNS)} FROM analyses "
            "ORDER BY id DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
    return {"total": total, "items": [dict(r) for r in rows]}


def get_analysis(analysis_id: int) -> dict | None:
    with closing(_connect()) as conn:
        row = conn.execute(
            f"SELECT {', '.join(SUMMARY_COLUMNS)}, request_json, result_json "
            "FROM analyses WHERE id = ?",
            (analysis_id,),
        ).fetchone()
    if row is None:
        return None
    entry = {key: row[key] for key in SUMMARY_COLUMNS}
    entry["request"] = json.loads(row["request_json"])
    entry["result"] = json.loads(row["result_json"])
    return entry


def delete_analysis(analysis_id: int) -> bool:
    with closing(_connect()) as conn, conn:
        return conn.execute("DELETE FROM analyses WHERE id = ?", (analysis_id,)).rowcount > 0


def clear_history() -> int:
    with closing(_connect()) as conn, conn:
        return conn.execute("DELETE FROM analyses").rowcount
