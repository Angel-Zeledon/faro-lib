"""The planning clock: ONE source of "today" for the whole status computation.

The semáforo used to read the date from four places: Python's `date.today()`,
`datetime.now(timezone.utc)`, and the database's `CURRENT_DATE` / `NOW()`. A test
could freeze only the Python half, so a golden number moved the day the calendar
did. Every READ on the status path now takes its date from here, and the three
queries that compared against the database clock receive it as a parameter.

Writes (`created_at DEFAULT NOW()`, `sent_at = NOW()`) keep the real clock: that
is when the thing really happened.

Outside `frozen()` the clock is the real one, so no number changes in production.
"""
from __future__ import annotations

import contextlib
import contextvars
from datetime import date, datetime, time, timezone
from typing import Iterator, Optional

_FROZEN: contextvars.ContextVar[Optional[date]] = contextvars.ContextVar(
    "planning_clock_frozen", default=None)


def today() -> date:
    """The planning date: the frozen one, else `date.today()`."""
    frozen_on = _FROZEN.get()
    return frozen_on if frozen_on is not None else date.today()


def frozen_as_of() -> Optional[date]:
    """The frozen day, or None on the real clock. Stored with anything computed
    under a freeze so a frozen result is never mistaken for a live one."""
    return _FROZEN.get()


def now() -> datetime:
    """The planning instant, tz-aware UTC: `as_of` at 12:00 UTC while frozen,
    else `datetime.now(timezone.utc)`."""
    frozen_on = _FROZEN.get()
    if frozen_on is not None:
        return datetime.combine(frozen_on, time(12, 0), tzinfo=timezone.utc)
    return datetime.now(timezone.utc)


@contextlib.contextmanager
def frozen(as_of: date) -> Iterator[None]:
    """Freeze `today()` / `now()` (Python AND the SQL that is fed from them)."""
    token = _FROZEN.set(as_of)
    try:
        yield
    finally:
        _FROZEN.reset(token)
