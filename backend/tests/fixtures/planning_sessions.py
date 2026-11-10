"""Sessions a planning endpoint accepts.

Every planning endpoint (the semaforo, log-po, the briefing, the PDF report,
scenarios...) refuses a session id that is not a COMPLETED, active session of
the caller's tenant: 404 `session_not_found` for an id it does not know, 409
`planning_session_not_usable` (reason `not_completed`) for one still in DRAFT
... RUNNING. Tests that only need "some run" to plan on, or that store a
forecast on a freshly created session and read the semaforo back, use these.
"""

from typing import Optional
from uuid import uuid4

from backend.db.connection import execute


def completed_session(tenant_id: str, name: Optional[str] = None,
                      session_id: Optional[str] = None) -> str:
    """Insert a COMPLETED session row for the tenant and return its id."""
    sid = session_id or f"sess_{uuid4().hex[:12]}"
    execute(
        """INSERT INTO sessions (id, tenant_id, name, status, created_by)
           VALUES (%s, %s, %s, 'COMPLETED', 'usr_test')""",
        (sid, tenant_id, name or "planning-test"))
    return sid


def mark_completed(session_id: str) -> str:
    """Flip an existing session (created by `create_session`, so DRAFT) to
    COMPLETED, as a finished training run would."""
    execute("UPDATE sessions SET status = 'COMPLETED' WHERE id = %s", (session_id,))
    return session_id


def completed(session: dict) -> dict:
    """The conftest `test_session` (DRAFT) as a finished run. A module whose
    tests all plan on it overrides the fixture with:

        @pytest.fixture
        def test_session(test_session):
            return completed(test_session)
    """
    mark_completed(session["id"])
    return {**session, "status": "COMPLETED"}


def tenant_of(headers: dict) -> str:
    """The tenant of a `Authorization: Bearer <jwt>` header dict."""
    from backend.auth.jwt_handler import decode_token
    token = headers["Authorization"].split(" ", 1)[1]
    return decode_token(token)["tenant_id"]
