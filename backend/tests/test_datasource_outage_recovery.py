"""A customer database that was down for a while must not stop the automation for good.

Found in production on 2026-11-29: one failed attempt (a scheduled re-forecast, or
someone pressing "Test connection" during an outage) left the source in `error`,
and every gate — query, materialize, stock sync, sales sync — refused it from then
on with `data_source_not_connected`. Nothing automatic ever set it back to
`connected`, so a periodic forecast over a database stopped silently after the
first outage. A failure that only time fixes now lets the next run try, and the
first success marks the source connected; a wrong password still stops
everything until a person acts.

Real end-to-end: the source points at the test Postgres itself.
"""

from uuid import uuid4

import pytest

from backend.db.connection import execute, query_one
from backend.tests.test_sql_materialize import _own_db_config


@pytest.fixture
def source(client, auth_headers):
    table = f"pytest_outage_{uuid4().hex[:8]}"
    execute(f"CREATE TABLE {table} (fecha DATE, sku TEXT, ventas NUMERIC)")
    execute(f"INSERT INTO {table} VALUES ('2026-01-01','A',3),('2026-01-02','A',4)")
    r = client.post("/api/v1/data-sources/sql", json={"name": f"erp-{uuid4().hex[:6]}", **_own_db_config()},
                    headers=auth_headers)
    assert r.status_code == 200, r.text
    src = r.json()["data"]
    assert client.post(f"/api/v1/data-sources/{src['id']}/test-connection",
                       headers=auth_headers).json()["data"]["ok"] is True
    yield src, table
    execute(f"DROP TABLE IF EXISTS {table}")


def _status(source_id):
    row = query_one("SELECT connection_status, sql_config FROM datasets WHERE id = %s", (source_id,))
    return row["connection_status"], (row["sql_config"] or {}).get("last_failure_code")


def _fail(source_id, tenant_id, code):
    from backend.datasources.service import mark_failed
    mark_failed(tenant_id, source_id, code)


def test_an_outage_does_not_block_the_next_query_and_a_success_heals_the_source(
        client, auth_headers, test_tenant, source):
    src, table = source
    _fail(src["id"], test_tenant["id"], "data_source_host_unreachable")
    assert _status(src["id"]) == ("error", "data_source_host_unreachable")

    r = client.post(f"/api/v1/data-sources/{src['id']}/execute-query",
                    json={"sql": f"select count(*) as n from {table}"}, headers=auth_headers)
    assert r.status_code == 200, r.text
    assert r.json()["data"]["rows"][0]["n"] == 2
    assert _status(src["id"]) == ("connected", None)


def test_after_an_outage_a_materialize_runs_and_heals(client, auth_headers, test_tenant, source):
    src, table = source
    _fail(src["id"], test_tenant["id"], "data_source_connect_timeout")
    r = client.post(f"/api/v1/data-sources/{src['id']}/materialize",
                    json={"sql": f"select * from {table}"}, headers=auth_headers)
    assert r.status_code == 200, r.text
    assert _status(src["id"])[0] == "connected"
    assert query_one("SELECT row_count FROM datasets WHERE parent_id = %s", (src["id"],))["row_count"] == 2


def test_a_wrong_password_still_stops_everything_until_a_person_acts(
        client, auth_headers, test_tenant, source):
    src, table = source
    _fail(src["id"], test_tenant["id"], "data_source_auth_failed")
    for path, body in ((f"/api/v1/data-sources/{src['id']}/execute-query", {"sql": f"select 1 from {table}"}),
                       (f"/api/v1/data-sources/{src['id']}/materialize", {"sql": f"select * from {table}"})):
        r = client.post(path, json=body, headers=auth_headers)
        assert r.status_code == 400 and r.json()["error_code"] == "data_source_not_connected", r.text
    assert _status(src["id"]) == ("error", "data_source_auth_failed")
    assert query_one("SELECT count(*) AS n FROM datasets WHERE parent_id = %s", (src["id"],))["n"] == 0


def test_an_error_with_no_recorded_cause_is_not_retried(client, auth_headers, test_tenant, source):
    """A source left in `error` before the cause was recorded is treated as needing a person."""
    src, table = source
    execute("UPDATE datasets SET connection_status = 'error' WHERE id = %s", (src["id"],))
    r = client.post(f"/api/v1/data-sources/{src['id']}/execute-query",
                    json={"sql": f"select 1 from {table}"}, headers=auth_headers)
    assert r.status_code == 400 and r.json()["error_code"] == "data_source_not_connected"


def test_a_failed_connection_test_records_its_cause_and_a_passing_one_clears_it(
        client, auth_headers, test_tenant, source):
    src, _ = source
    good = dict(query_one("SELECT sql_config FROM datasets WHERE id = %s", (src["id"],))["sql_config"])
    execute("UPDATE datasets SET sql_config = sql_config || '{\"port\": 1}'::jsonb WHERE id = %s", (src["id"],))
    r = client.post(f"/api/v1/data-sources/{src['id']}/test-connection", headers=auth_headers)
    assert r.json()["data"]["ok"] is False
    status, code = _status(src["id"])
    assert status == "error" and code, code
    execute("UPDATE datasets SET sql_config = sql_config || jsonb_build_object('port', %s::int) WHERE id = %s",
            (good["port"], src["id"]))
    assert client.post(f"/api/v1/data-sources/{src['id']}/test-connection",
                       headers=auth_headers).json()["data"]["ok"] is True
    assert _status(src["id"]) == ("connected", None)


def test_viewer_still_cannot_run_a_query_on_a_recovering_source(
        client, viewer_headers, test_tenant, source):
    src, table = source
    _fail(src["id"], test_tenant["id"], "data_source_host_unreachable")
    r = client.post(f"/api/v1/data-sources/{src['id']}/execute-query",
                    json={"sql": f"select 1 from {table}"}, headers=viewer_headers)
    assert r.status_code == 403
    assert _status(src["id"]) == ("error", "data_source_host_unreachable")
