"""Shared test setup for tests/ and backend/tests/."""

import pytest


@pytest.fixture(autouse=True)
def _fresh_review_cache():
    # Tests swap in fake models; a result cached by one test must not leak into another.
    from ai_engine import reviewer
    reviewer.clear_cache()
    yield
    reviewer.clear_cache()
