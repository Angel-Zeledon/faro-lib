"""Issues raised while reading a file against the data contract."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


@dataclass(frozen=True)
class Issue:
    """One finding about a file. `code` is a catalogue code (never prose); `params` fill it in."""
    code: str
    severity: Literal["block", "ask", "warn", "info"]
    params: dict = field(default_factory=dict)
    column: str | None = None
    lines: tuple[int, ...] = ()


class FormatError(ValueError):
    """A single value that is not in any accepted format. `code` is a contract row code."""

    def __init__(self, code: str, params: dict | None = None):
        self.code = code
        self.params = dict(params or {})
        super().__init__(f"{code}: {self.params}")
