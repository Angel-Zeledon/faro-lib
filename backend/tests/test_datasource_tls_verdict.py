"""The tls stage of the connection test, judged from the server's own view of
the session. Behind a PostgreSQL pooler (Supabase, PgBouncer, RDS Proxy) that
view describes the pooler's hop, not ours; our link is guaranteed by libpq in
require / verify-*. Found 2026-11-03: every Supabase connection was refused."""
from backend.datasources.probe import FAILED, OK, SKIPPED, WARNING, tls_verdict


def test_postgres_behind_a_pooler_with_require_is_ok():
    status, code, _params, detail = tls_verdict("postgresql", "require", {"encrypted": False, "detail": None})
    assert status == OK and code is None and detail["via_pooler"] is True


def test_postgres_verify_full_behind_a_pooler_is_ok():
    assert tls_verdict("postgresql", "verify-full", {"encrypted": False})[0] == OK


def test_mysql_that_did_not_negotiate_with_require_still_fails():
    status, code, params, _ = tls_verdict("mysql", "require", {"encrypted": False})
    assert status == FAILED and code == "data_source_tls_failed" and params == {"reason": "not_negotiated"}


def test_encrypted_session_is_ok_with_its_cipher():
    status, _c, _p, detail = tls_verdict("postgresql", "require", {"encrypted": True, "detail": "TLSv1.3 AES"})
    assert status == OK and detail["cipher"] == "TLSv1.3 AES"


def test_prefer_without_tls_still_warns():
    assert tls_verdict("postgresql", "prefer", {"encrypted": False})[:2] == (WARNING, "data_source_tls_not_used")


def test_disable_without_tls_still_warns():
    assert tls_verdict("postgresql", "disable", {"encrypted": False})[:2] == (WARNING, "data_source_tls_disabled")


def test_unknown_state_with_prefer_is_skipped():
    assert tls_verdict("postgresql", "prefer", {"encrypted": None})[0] == SKIPPED
