"""Which sessions may drive planning: ONE definition for every reader.

A session drives planning (the semaforo, /hoy, purchase orders, alerts, the
digest, scenarios, scheduled retrains) only when it is COMPLETED, not archived
and not a back-test:

- an archived session is out of the working library on purpose (CLAUDE.md:
  sessions are permanent, archiving is how one is retired);
- a back-test (`sessions.is_backtest`) was trained on deliberately truncated
  history to be graded against what really happened. Planning on it means
  ordering against a forecast that stops before today; retraining it on a
  schedule turns that truncated file into an ordinary session which then
  becomes the active plan.

This rule used to be repeated as a hand-written WHERE clause in every query that
picked "the newest completed session", and each new reader had to remember the
two extra conditions. One that forgot (the schedule form, the scenario picker)
offered a back-test as something to plan on. Every reader now takes the SQL
predicate or the Python check from here.
"""

from __future__ import annotations

from typing import Mapping, Optional

from backend.db.connection import query_one
from backend.errors import AppError

# Why a session cannot drive planning — stable codes carried in AppError params.
REASON_NOT_COMPLETED = "not_completed"
REASON_ARCHIVED = "archived"
REASON_BACKTEST = "backtest"

# The code a session id that does not exist in the tenant is answered with —
# the same one the session endpoints use.
SESSION_NOT_FOUND = "session_not_found"


def _col(alias: str, name: str) -> str:
    return f"{alias}.{name}" if alias else name


def eligible_sql(alias: str = "") -> str:
    """SQL predicate: the session is neither archived nor a back-test, whatever
    its status. For queries that pick a session family or count candidates
    before training finishes."""
    return (f"{_col(alias, 'archived_at')} IS NULL "
            f"AND NOT COALESCE({_col(alias, 'is_backtest')}, FALSE)")


def planning_sql(alias: str = "") -> str:
    """SQL predicate: the session may drive planning right now (COMPLETED, not
    archived, not a back-test). `alias` is the table alias, if any."""
    return f"{_col(alias, 'status')} = 'COMPLETED' AND {eligible_sql(alias)}"


def unusable_reason(session: Mapping) -> Optional[str]:
    """Why this session row cannot drive planning, or None when it can. The
    Python twin of `planning_sql`, checked in the same order everywhere."""
    if session.get("status") != "COMPLETED":
        return REASON_NOT_COMPLETED
    if session.get("archived_at") is not None:
        return REASON_ARCHIVED
    if session.get("is_backtest"):
        return REASON_BACKTEST
    return None


def refuse_unusable_session(tenant_id: str, session_id: str, *, code: str,
                            message: str) -> None:
    """Refuse a session id that cannot drive planning.

    - not in this tenant (a typo, a deleted id, another tenant's id): 404
      `session_not_found`, the code every session-scoped endpoint uses;
    - in this tenant but not usable: 409 `code` with `params.reason` =
      not_completed | archived | backtest (`unusable_reason`, same order).

    `not_completed` covers every status but COMPLETED (DRAFT ... QUEUED,
    RUNNING, FAILED): such a session has no forecast yet, so planning on it
    answered with an empty semaforo, a zero-line order or a briefing that said
    "nothing to buy" when nothing had been computed."""
    row = query_one(
        "SELECT status, archived_at, is_backtest FROM sessions "
        "WHERE id = %s AND tenant_id = %s",
        (session_id, tenant_id))
    if not row:
        raise AppError(SESSION_NOT_FOUND, "Session not found", status_code=404)
    reason = unusable_reason(row)
    if reason:
        raise AppError(code, message, status_code=409, params={"reason": reason})


# The one code every planning endpoint answers with when it is handed a
# session that must not drive planning (the semaforo, purchase orders, the
# briefing, the optimizer, the exports).
PLANNING_SESSION_NOT_USABLE = "planning_session_not_usable"


def refuse_non_planning_session(tenant_id: str, session_id: Optional[str]) -> None:
    """Refuse a session id passed EXPLICITLY to a planning endpoint when it
    cannot drive planning: 404 `session_not_found` when it is not in the
    tenant, 409 `planning_session_not_usable` (`params.reason` = not_completed
    | archived | backtest) otherwise.

    The resolvers never pick one, and the screens filter them out of every
    picker, but an endpoint that takes `session_id` used to plan on whatever it
    was given: a deep link, an API key or the assistant could order against a
    forecast trained on truncated history, or against a run retired from the
    library. None / empty is a no-op (the caller resolves the active session,
    which is always eligible). The what-if replay reads back-test forecasts on
    purpose and calls the service layer directly, so it is untouched."""
    # Only a real id: a router function called directly (the assistant, MCP)
    # may hand over an unfilled FastAPI `Query(...)` default instead of None.
    if not isinstance(session_id, str) or not session_id:
        return
    refuse_unusable_session(
        tenant_id, session_id, code=PLANNING_SESSION_NOT_USABLE,
        message="Planning runs on a completed, active forecast: not on an "
                "unfinished run, a back-test or an archived session.")
