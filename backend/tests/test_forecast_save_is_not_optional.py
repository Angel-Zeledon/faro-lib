"""Saving a run's forecasts is not optional (2026-11-03).

A save the database refused (killed for memory in production) was logged as a
warning and the job still ended COMPLETED with no forecasts stored. Now it is
retried and, when it still cannot be saved, the job fails and says why. The
write runs on its own connection so the database hands the memory back."""
import pytest

from backend.db import session_store
from backend.db.connection import query_one
from backend.workers import runner


def test_a_refused_save_is_retried_and_then_succeeds(monkeypatch):
    calls = []

    def flaky(tid, sid, value):
        calls.append(sid)
        if len(calls) < 3:
            raise RuntimeError("server closed the connection unexpectedly")

    monkeypatch.setattr(session_store, "set_forecasts", flaky)
    runner._save_forecasts("t", "s", {"A": {}}, wait_s=(0.0, 0.0))
    assert len(calls) == 3


def test_a_save_that_never_works_fails_the_job_instead_of_completing_it(monkeypatch):
    monkeypatch.setattr(session_store, "set_forecasts",
                        lambda *a: (_ for _ in ()).throw(RuntimeError("out of memory")))
    with pytest.raises(RuntimeError, match="could not be saved after 3 attempts"):
        runner._save_forecasts("t", "s", {"A": {}}, wait_s=(0.0, 0.0))


def test_the_forecasts_land_in_the_database_through_their_own_connection(test_session, registered_user):
    tid = registered_user["tenant"]["id"]
    sid = test_session["id"]
    session_store.set_forecasts(tid, sid, {"SKU-1": {"lightgbm": {"forecast": [{"date": "2026-01-01", "value": 3}]}}})
    row = query_one("SELECT forecasts FROM session_results WHERE session_id = %s AND tenant_id = %s", (sid, tid))
    assert row["forecasts"]["SKU-1"]["lightgbm"]["forecast"][0]["value"] == 3
    # And a second save replaces it (ON CONFLICT), it does not fail.
    session_store.set_forecasts(tid, sid, {"SKU-2": {}})
    assert set(session_store.get_forecasts(tid, sid)) == {"SKU-2"}
