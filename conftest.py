"""Shared test setup for tests/ and backend/tests/."""

import pytest


@pytest.fixture(autouse=True)
def _fresh_review_cache():
    # Tests swap in fake models; a result cached by one test must not leak into another.
    from ai_engine import reviewer
    reviewer.clear_cache()
    yield
    reviewer.clear_cache()


@pytest.fixture(autouse=True)
def _temporary_history_db(tmp_path, monkeypatch):
    # API tests save analyses to history: keep them out of the real database.
    monkeypatch.setenv("PR_SENTINEL_HISTORY_DB", str(tmp_path / "history.db"))
