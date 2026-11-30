"""The one way this package says no."""
from __future__ import annotations


class QualityRefused(Exception):
    """The data cannot support an analysis. `code` is an English identifier the
    caller maps to user copy; `params` are the numbers that explain it."""

    def __init__(self, code: str, message: str, params: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.params = params or {}
