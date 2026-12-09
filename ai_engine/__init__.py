"""PR Sentinel AI engine: review a git diff and report risk, changes and issues."""

from .reviewer import review_code

__all__ = ["review_code"]
