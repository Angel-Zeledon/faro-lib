"""A snapshot keeps the query that produced it.

Found in production on 2026-11-29 (tests/prod_qa, flow F13): running an
exploratory query on another table of the customer's database and pressing
"Usar como dataset" replaced the source's saved query. Two things read that
query afterwards and both went wrong silently:

* the live sales sync of that source stopped (`sales_append_columns_differ`);
* a scheduled re-forecast of a session trained on an earlier snapshot
  re-materialized the NEW query - a forecast retrained on another table.

Real end-to-end for the materialize part: the source points at the test
Postgres itself.
"""

from uuid import uuid4

import pytest

from backend.db.connection import execute, query_one
from backend.tests.test_sql_materialize import _own_db_config


@pytest.fixture
def tables():
    a, b = f"pytest_sales_{uuid4().hex[:6]}", f"pytest_other_{uuid4().hex[:6]}"
    execute(f"CREATE TABLE {a} (fecha DATE, sku TEXT, unidades NUMERIC)")
    execute(f"INSERT INTO {a} VALUES ('2026-01-01','A',3),('2026-01-02','A',4)")
    execute(f"CREATE TABLE {b} (x INT)")
    execute(f"INSERT INTO {b} VALUES (1)")
    yield a, b
    execute(f"DROP TABLE IF EXISTS {a}")
    execute(f"DROP TABLE IF EXISTS {b}")


@pytest.fixture
def source(client, analyst_headers):
    r = client.post("/api/v1/data-sources/sql", json={"name": f"erp-{uuid4().hex[:6]}", **_own_db_config()},
                    headers=analyst_headers)
    assert r.status_code == 200, r.text
    src = r.json()["data"]
    assert client.post(f"/api/v1/data-sources/{src['id']}/test-connection",
                       headers=analyst_headers).json()["data"]["ok"] is True
    return src


def _saved(dataset_id):
    return query_one("SELECT saved_query FROM datasets WHERE id = %s", (dataset_id,))["saved_query"]


def test_each_snapshot_keeps_the_query_that_made_it(client, analyst_headers, source, tables):
    a, b = tables
    first = client.post(f"/api/v1/data-sources/{source['id']}/materialize",
                        json={"sql": f"select * from {a}"}, headers=analyst_headers).json()["data"]
    second = client.post(f"/api/v1/data-sources/{source['id']}/materialize",
                         json={"sql": f"select * from {b}"}, headers=analyst_headers).json()["data"]
    assert _saved(first["id"]) == f"select * from {a}"
    assert _saved(second["id"]) == f"select * from {b}"


def test_without_a_sales_sync_the_source_still_remembers_the_last_query(client, analyst_headers, source, tables):
    _, b = tables
    r = client.post(f"/api/v1/data-sources/{source['id']}/materialize",
                    json={"sql": f"select * from {b}"}, headers=analyst_headers)
    assert r.status_code == 200, r.text
    assert _saved(source["id"]) == f"select * from {b}"


def test_an_exploration_does_not_swap_the_query_of_a_live_sales_sync(
        client, analyst_headers, test_tenant, source, tables):
    a, b = tables
    sales_sql = f"select fecha, sku, unidades from {a}"
    assert client.patch(f"/api/v1/data-sources/{source['id']}/query", json={"sql": sales_sql},
                        headers=analyst_headers).status_code == 200
    r = client.post(f"/api/v1/data-sources/{source['id']}/sales-sync", json={"date_column": "fecha"},
                    headers=analyst_headers)
    assert r.status_code in (200, 201), r.text

    r = client.post(f"/api/v1/data-sources/{source['id']}/materialize",
                    json={"sql": f"select * from {b}"}, headers=analyst_headers)
    assert r.status_code == 200, r.text
    assert _saved(source["id"]) == sales_sql

    run = client.post(f"/api/v1/data-sources/{source['id']}/sales-sync/run", headers=analyst_headers)
    assert run.status_code == 200
    assert run.json()["data"]["run"].get("error") is None, run.text
    assert query_one("SELECT status FROM sales_syncs WHERE source_id = %s", (source["id"],))["status"] == "ok"


def test_a_scheduled_re_forecast_re_reads_the_snapshot_query_not_the_latest_one(
        test_tenant, tmp_path, monkeypatch):
    from backend.datasources import service as ds_svc
    from backend.sessions import retrain_service
    from backend.tests.test_scheduled_retrain_freshness import _dataset, _schedule, _template

    tid = test_tenant["id"]
    src_id = f"ds_{uuid4().hex[:8]}"
    execute("INSERT INTO datasets (id, tenant_id, name, source_type, connection_status, saved_query, uploaded_by) "
            "VALUES (%s,%s,'ERP','sql','connected','select * from other_table','usr_test')", (src_id, tid))
    snap = tmp_path / "snap.csv"
    snap.write_text("sku,date,qty\na,2026-01-01,1\n")
    snap_id = _dataset(tid, snap, parent_id=src_id, name="ERP (SQL)")
    execute("UPDATE datasets SET saved_query = 'select fecha, sku from ventas' WHERE id = %s", (snap_id,))
    template = _template(tid, snap_id)
    sched = _schedule(tid, template)

    seen = {}

    class _Stop(Exception):
        pass

    def _capture(tenant_id, user_id, source_id, sql=None, name=None):
        seen["sql"] = sql
        raise _Stop()

    monkeypatch.setattr(ds_svc, "materialize_sql_source", _capture)
    with pytest.raises(_Stop):
        retrain_service.launch_scheduled_retrain(tid, sched, template)
    assert seen["sql"] == "select fecha, sku from ventas"
