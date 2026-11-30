"""Sales kept in step with the company's own database (backend/sales_sync/).

Real end to end: the "customer database" is a throwaway table in the same
Postgres the tests run on, so every read goes through the real driver, the
read-only session and the SQL guard. Assertions read the stored file and the
database rows, not the response echo.
"""
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

import pytest

from backend.config import settings
from backend.db.connection import execute, query, query_one


def _own_db_config():
    u = urlparse(settings.database_url)
    return {
        "host": u.hostname or "127.0.0.1", "port": u.port or 5432,
        "database": (u.path or "/postgres").lstrip("/"),
        "username": u.username or "postgres", "password": u.password or "",
        "engine": "postgresql",
    }


TODAY = date(2026, 11, 1)


def _d(days_ago: int) -> str:
    return (TODAY - timedelta(days=days_ago)).isoformat()


@pytest.fixture
def erp():
    """The customer's sales table: one product, daily, the last 40 days, plus a
    second line of the same product on the newest day (an invoice with two lines)."""
    table = f"pytest_sync_sales_{uuid4().hex[:8]}"
    execute(f"CREATE TABLE {table} (fecha DATE NOT NULL, sku TEXT NOT NULL, ventas NUMERIC NOT NULL)")
    rows = [(_d(i), "SKU-A", 10 + i) for i in range(40)] + [(_d(0), "SKU-A", 3)]
    for f, s, v in rows:
        execute(f"INSERT INTO {table} (fecha, sku, ventas) VALUES (%s,%s,%s)", (f, s, v))
    yield table
    execute(f"DROP TABLE IF EXISTS {table}")


def _source(client, headers, sql):
    resp = client.post("/api/v1/data-sources/sql",
                       json={"name": f"erp-{uuid4().hex[:6]}", **_own_db_config()}, headers=headers)
    assert resp.status_code == 200, resp.text
    src = resp.json()["data"]
    assert client.post(f"/api/v1/data-sources/{src['id']}/test-connection",
                       headers=headers).json()["data"]["ok"] is True
    resp = client.patch(f"/api/v1/data-sources/{src['id']}/query", json={"sql": sql},
                        headers=headers)
    assert resp.status_code == 200, resp.text
    return src


@pytest.fixture
def source(client, auth_headers, erp):
    return _source(client, auth_headers, f"SELECT fecha, sku, ventas FROM {erp}")


def _rows_of(tid, dataset_id):
    import csv
    path = query_one("SELECT file_path FROM datasets WHERE id=%s AND tenant_id=%s",
                     (dataset_id, tid))["file_path"]
    with open(path, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _sync_row(tid, source_id):
    return query_one("SELECT * FROM sales_syncs WHERE tenant_id=%s AND source_id=%s",
                     (tid, source_id))


def _create(client, headers, source_id, **body):
    body.setdefault("date_column", "fecha")
    return client.post(f"/api/v1/data-sources/{source_id}/sales-sync", json=body, headers=headers)


def _run(client, headers, source_id):
    resp = client.post(f"/api/v1/data-sources/{source_id}/sales-sync/run", headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


class TestCreate:
    def test_a_viewer_cannot_start_a_sync(self, client, viewer_headers, test_tenant, source):
        resp = _create(client, viewer_headers, source["id"])
        assert resp.status_code == 403
        assert _sync_row(test_tenant["id"], source["id"]) is None
        assert query("SELECT id FROM datasets WHERE parent_id=%s", (source["id"],)) == []

    def test_an_analyst_loads_everything_once_into_one_dataset(
            self, client, analyst_headers, test_tenant, source):
        tid = test_tenant["id"]
        resp = _create(client, analyst_headers, source["id"], interval_minutes=60, window_days=7)
        assert resp.status_code == 200, resp.text
        sync = _sync_row(tid, source["id"])
        assert sync["interval_minutes"] == 60 and sync["window_days"] == 7
        assert sync["latest_date"] == TODAY
        # The column is a real DATE: the next windows are cut by the database.
        assert sync["date_filter"] == "database"
        ds = query_one("SELECT * FROM datasets WHERE id=%s", (sync["dataset_id"],))
        assert ds["parent_id"] == source["id"] and ds["source_type"] == "file"
        assert ds["row_count"] == 41
        assert len(_rows_of(tid, sync["dataset_id"])) == 41

    def test_the_date_column_is_found_from_the_headers(
            self, client, auth_headers, test_tenant, source):
        resp = client.post(f"/api/v1/data-sources/{source['id']}/sales-sync", json={},
                           headers=auth_headers)
        assert resp.status_code == 200, resp.text
        sync = _sync_row(test_tenant["id"], source["id"])
        assert sync["date_column"] == "fecha"
        # A guessed column was not watched while loading: it starts with the
        # always-correct local cut and earns the database cut on its first run.
        assert sync["date_filter"] == "local"

    def test_an_unknown_date_column_is_asked_for_and_nothing_is_left_behind(
            self, client, auth_headers, test_tenant, erp):
        src = _source(client, auth_headers,
                      f"SELECT fecha AS dia_x, sku AS cod, ventas AS q FROM {erp}")
        before = query_one("SELECT COUNT(*) AS n FROM datasets WHERE tenant_id=%s",
                           (test_tenant["id"],))["n"]
        resp = client.post(f"/api/v1/data-sources/{src['id']}/sales-sync", json={},
                           headers=auth_headers)
        assert resp.status_code == 400
        err = resp.json()
        assert "sales_sync_date_column_unknown" in str(err)
        assert "dia_x" in str(err)
        assert _sync_row(test_tenant["id"], src["id"]) is None
        assert query_one("SELECT COUNT(*) AS n FROM datasets WHERE tenant_id=%s",
                         (test_tenant["id"],))["n"] == before

    def test_a_source_cannot_be_synced_twice(self, client, auth_headers, test_tenant, source):
        assert _create(client, auth_headers, source["id"]).status_code == 200
        resp = _create(client, auth_headers, source["id"])
        assert resp.status_code == 409
        assert query_one("SELECT COUNT(*) AS n FROM sales_syncs WHERE source_id=%s",
                         (source["id"],))["n"] == 1


class TestRun:
    def test_new_sales_arrive_and_the_newest_day_moves(
            self, client, auth_headers, test_tenant, source, erp):
        tid = test_tenant["id"]
        _create(client, auth_headers, source["id"], window_days=7)
        tomorrow = (TODAY + timedelta(days=1)).isoformat()
        execute(f"INSERT INTO {erp} VALUES (%s,'SKU-A',99), (%s,'SKU-B',5)", (tomorrow, tomorrow))

        out = _run(client, auth_headers, source["id"])
        assert out["run"]["error"] is None and out["run"]["changed"] is True
        sync = _sync_row(tid, source["id"])
        assert sync["latest_date"] == TODAY + timedelta(days=1)
        assert sync["status"] == "ok" and sync["last_error_code"] is None
        rows = _rows_of(tid, sync["dataset_id"])
        assert len(rows) == 43
        assert {r["sku"] for r in rows if r["fecha"] == tomorrow} == {"SKU-A", "SKU-B"}
        ds = query_one("SELECT row_count, original_filename FROM datasets WHERE id=%s",
                       (sync["dataset_id"],))
        assert ds["row_count"] == 43
        # The name every picker shows survives the file being swapped.
        assert ds["original_filename"].endswith("(live).csv"), ds["original_filename"]
        # The connection's own card counts what its data now holds.
        assert query_one("SELECT row_count FROM datasets WHERE id=%s",
                         (source["id"],))["row_count"] == 43

    def test_a_cancelled_sale_disappears_but_history_outside_the_window_stays(
            self, client, auth_headers, test_tenant, source, erp):
        tid = test_tenant["id"]
        _create(client, auth_headers, source["id"], window_days=7)
        # Cancelled inside the window, and an old day purged from the ERP.
        execute(f"DELETE FROM {erp} WHERE fecha = %s", (_d(2),))
        execute(f"DELETE FROM {erp} WHERE fecha = %s", (_d(30),))

        out = _run(client, auth_headers, source["id"])
        assert out["run"]["error"] is None
        days = [r["fecha"] for r in _rows_of(tid, _sync_row(tid, source["id"])["dataset_id"])]
        assert _d(2) not in days, "a sale cancelled in the database is still stored"
        assert _d(30) in days, "history outside the window was rewritten"

    def test_two_lines_of_one_product_on_one_day_are_both_kept(
            self, client, auth_headers, test_tenant, source, erp):
        tid = test_tenant["id"]
        _create(client, auth_headers, source["id"], window_days=7)
        execute(f"INSERT INTO {erp} VALUES (%s,'SKU-A',1)", (_d(1),))
        _run(client, auth_headers, source["id"])
        rows = _rows_of(tid, _sync_row(tid, source["id"])["dataset_id"])
        assert len([r for r in rows if r["fecha"] == _d(0)]) == 2
        assert len([r for r in rows if r["fecha"] == _d(1)]) == 2

    def test_an_unchanged_database_writes_nothing(
            self, client, auth_headers, test_tenant, source):
        from backend.storage import paths
        tid = test_tenant["id"]
        _create(client, auth_headers, source["id"], window_days=7)
        sync = _sync_row(tid, source["id"])
        path = Path(query_one("SELECT file_path FROM datasets WHERE id=%s",
                              (sync["dataset_id"],))["file_path"])
        before = path.read_bytes()

        out = _run(client, auth_headers, source["id"])
        assert out["run"]["error"] is None and out["run"]["changed"] is False
        assert path.read_bytes() == before
        assert not (paths.dataset_dir(tid, sync["dataset_id"]) / "previous").exists()

    def test_a_changed_run_keeps_the_previous_file_compressed(
            self, client, auth_headers, test_tenant, source, erp):
        import gzip
        from backend.storage import paths
        tid = test_tenant["id"]
        _create(client, auth_headers, source["id"], window_days=7)
        sync = _sync_row(tid, source["id"])
        path = Path(query_one("SELECT file_path FROM datasets WHERE id=%s",
                              (sync["dataset_id"],))["file_path"])
        before = path.read_bytes()
        execute(f"UPDATE {erp} SET ventas = 1 WHERE fecha = %s", (_d(3),))
        _run(client, auth_headers, source["id"])
        kept = list((paths.dataset_dir(tid, sync["dataset_id"]) / "previous").rglob("*.gz"))
        assert len(kept) == 1
        assert gzip.decompress(kept[0].read_bytes()) == before

    def test_a_window_that_empties_is_refused_and_the_history_kept(
            self, client, auth_headers, test_tenant, source, erp):
        tid = test_tenant["id"]
        _create(client, auth_headers, source["id"], window_days=7)
        execute(f"DELETE FROM {erp} WHERE fecha >= %s", (_d(7),))

        out = _run(client, auth_headers, source["id"])
        assert out["run"]["error"] == "sales_sync_window_shrank"
        sync = _sync_row(tid, source["id"])
        assert sync["status"] == "error"
        assert sync["last_error_code"] == "sales_sync_window_shrank"
        assert len(_rows_of(tid, sync["dataset_id"])) == 41
        assert query_one(
            "SELECT 1 AS x FROM activity_logs WHERE tenant_id=%s AND action='sales_sync.run_failed'",
            (tid,)) is not None

    def test_text_dates_are_cut_here_and_still_right(
            self, client, auth_headers, test_tenant, erp):
        tid = test_tenant["id"]
        src = _source(client, auth_headers,
                      f"SELECT to_char(fecha, 'DD/MM/YYYY') AS fecha, sku, ventas FROM {erp}")
        assert _create(client, auth_headers, src["id"], window_days=7).status_code == 200
        assert _sync_row(tid, src["id"])["date_filter"] == "local"
        execute(f"DELETE FROM {erp} WHERE fecha = %s", (_d(2),))
        execute(f"INSERT INTO {erp} VALUES (%s,'SKU-C',4)", (_d(1),))
        out = _run(client, auth_headers, src["id"])
        assert out["run"]["error"] is None
        sync = _sync_row(tid, src["id"])
        # A text column must never earn the database cut.
        assert sync["date_filter"] == "local"
        rows = _rows_of(tid, sync["dataset_id"])
        gone = (TODAY - timedelta(days=2)).strftime("%d/%m/%Y")
        assert gone not in {r["fecha"] for r in rows}
        assert "SKU-C" in {r["sku"] for r in rows}
        assert len(rows) == 41

    def test_a_deleted_dataset_stops_the_sync(
            self, client, auth_headers, test_tenant, source):
        tid = test_tenant["id"]
        _create(client, auth_headers, source["id"])
        sync = _sync_row(tid, source["id"])
        execute("UPDATE datasets SET file_path = %s WHERE id = %s",
                ("/nonexistent/data.csv", sync["dataset_id"]))
        out = _run(client, auth_headers, source["id"])
        assert out["run"]["error"] == "sales_sync_dataset_missing"
        assert _sync_row(tid, source["id"])["status"] == "blocked"

    def test_resuming_a_blocked_sync_drops_the_old_reason(
            self, client, auth_headers, test_tenant, source):
        # Prod QA 2026-11-30: after "Reanudar" the card read "Al día" next to the
        # stale block message, because the error stayed on the row until a run
        # succeeded. The next run tells the truth again if nothing was fixed.
        tid = test_tenant["id"]
        _create(client, auth_headers, source["id"])
        sync = _sync_row(tid, source["id"])
        execute("UPDATE datasets SET file_path = %s WHERE id = %s",
                ("/nonexistent/data.csv", sync["dataset_id"]))
        _run(client, auth_headers, source["id"])
        blocked = _sync_row(tid, source["id"])
        assert blocked["status"] == "blocked"
        assert blocked["last_error_code"] == "sales_sync_dataset_missing"
        resp = client.patch(f"/api/v1/data-sources/{source['id']}/sales-sync",
                            json={"enabled": True}, headers=auth_headers)
        assert resp.status_code == 200, resp.text
        resumed = _sync_row(tid, source["id"])
        assert resumed["status"] == "ok"
        assert resumed["last_error_code"] is None and resumed["last_error_params"] is None
        # Nothing was fixed: the next run blocks again and says why.
        out = _run(client, auth_headers, source["id"])
        assert out["run"]["error"] == "sales_sync_dataset_missing"
        again = _sync_row(tid, source["id"])
        assert again["status"] == "blocked" and again["last_error_code"] == "sales_sync_dataset_missing"

    def test_a_viewer_cannot_run_or_change_a_sync(
            self, client, auth_headers, viewer_headers, test_tenant, source):
        tid = test_tenant["id"]
        _create(client, auth_headers, source["id"])
        before = _sync_row(tid, source["id"])
        assert client.post(f"/api/v1/data-sources/{source['id']}/sales-sync/run",
                           headers=viewer_headers).status_code == 403
        assert client.patch(f"/api/v1/data-sources/{source['id']}/sales-sync",
                            json={"enabled": False}, headers=viewer_headers).status_code == 403
        assert client.delete(f"/api/v1/data-sources/{source['id']}/sales-sync",
                             headers=viewer_headers).status_code == 403
        after = _sync_row(tid, source["id"])
        assert after["enabled"] is True and after["last_run_at"] == before["last_run_at"]

    def test_an_analyst_changes_and_stops_it_and_the_dataset_stays(
            self, client, analyst_headers, test_tenant, source):
        tid = test_tenant["id"]
        _create(client, analyst_headers, source["id"])
        resp = client.patch(f"/api/v1/data-sources/{source['id']}/sales-sync",
                            json={"interval_minutes": 1440, "window_days": 30},
                            headers=analyst_headers)
        assert resp.status_code == 200, resp.text
        sync = _sync_row(tid, source["id"])
        assert sync["interval_minutes"] == 1440 and sync["window_days"] == 30
        bad = client.patch(f"/api/v1/data-sources/{source['id']}/sales-sync",
                           json={"interval_minutes": 7}, headers=analyst_headers)
        assert bad.status_code == 400
        assert _sync_row(tid, source["id"])["interval_minutes"] == 1440
        assert client.delete(f"/api/v1/data-sources/{source['id']}/sales-sync",
                             headers=analyst_headers).status_code == 200
        assert _sync_row(tid, source["id"]) is None
        assert query_one("SELECT 1 AS x FROM datasets WHERE id=%s",
                         (sync["dataset_id"],)) is not None


class TestTheLoop:
    def test_only_due_syncs_are_claimed_and_a_run_sets_the_next_one(
            self, client, auth_headers, test_tenant, source):
        from backend.sales_sync import scheduler
        tid = test_tenant["id"]
        _create(client, auth_headers, source["id"])
        execute("UPDATE sales_syncs SET next_run_at = NOW() - INTERVAL '1 minute' "
                "WHERE source_id=%s", (source["id"],))
        scheduler.run_due_once(limit=50)
        sync = _sync_row(tid, source["id"])
        assert sync["lease_until"] is None
        nxt = query_one("SELECT next_run_at > NOW() + INTERVAL '5 hours' AS later "
                        "FROM sales_syncs WHERE id=%s", (sync["id"],))
        assert nxt["later"] is True


def _completed_session(tid, dataset_id, name="Weekly"):
    sid = f"sess_{uuid4().hex[:8]}"
    execute("INSERT INTO sessions (id, tenant_id, name, status, created_by, dataset_id) "
            "VALUES (%s,%s,%s,'COMPLETED','usr_test',%s)", (sid, tid, name, dataset_id))
    return sid


class TestForecastsFollow:
    def test_new_sales_wake_the_schedule_that_trains_on_them(
            self, client, auth_headers, test_tenant, source, erp):
        tid = test_tenant["id"]
        _create(client, auth_headers, source["id"])
        dataset_id = _sync_row(tid, source["id"])["dataset_id"]
        sid = _completed_session(tid, dataset_id)
        sched = f"sched-{uuid4().hex[:8]}"
        execute("INSERT INTO scheduled_jobs (id, tenant_id, session_id, cron_expr, next_run, "
                "retrain_mode) VALUES (%s,%s,%s,'0 6 * * 1',NOW() + INTERVAL '3 days','reforecast')",
                (sched, tid, sid))
        execute(f"INSERT INTO {erp} VALUES (%s,'SKU-A',7)", (_d(0),))
        out = _run(client, auth_headers, source["id"])
        assert out["run"]["reforecast"]["woken"] == 1
        assert query_one("SELECT next_run <= NOW() AS due FROM scheduled_jobs WHERE id=%s",
                         (sched,))["due"] is True

    def test_with_no_schedule_one_is_created_once_and_a_person_s_off_is_respected(
            self, client, auth_headers, test_tenant, source, erp):
        tid = test_tenant["id"]
        _create(client, auth_headers, source["id"])
        dataset_id = _sync_row(tid, source["id"])["dataset_id"]
        sid = _completed_session(tid, dataset_id)
        execute(f"INSERT INTO {erp} VALUES (%s,'SKU-A',7)", (_d(0),))
        _run(client, auth_headers, source["id"])
        jobs = query("SELECT * FROM scheduled_jobs WHERE tenant_id=%s AND session_id=%s",
                     (tid, sid))
        assert len(jobs) == 1 and jobs[0]["retrain_mode"] == "reforecast" and jobs[0]["enabled"]

        execute("UPDATE scheduled_jobs SET enabled = FALSE WHERE id=%s", (jobs[0]["id"],))
        execute(f"INSERT INTO {erp} VALUES (%s,'SKU-A',8)", (_d(0),))
        out = _run(client, auth_headers, source["id"])
        assert out["run"]["reforecast"] == {"woken": 0, "created": None}
        jobs = query("SELECT * FROM scheduled_jobs WHERE tenant_id=%s AND session_id=%s",
                     (tid, sid))
        assert len(jobs) == 1 and jobs[0]["enabled"] is False

    def test_reforecast_off_wakes_nothing(
            self, client, auth_headers, test_tenant, source, erp):
        tid = test_tenant["id"]
        _create(client, auth_headers, source["id"], reforecast_on_change=False)
        _completed_session(tid, _sync_row(tid, source["id"])["dataset_id"])
        execute(f"INSERT INTO {erp} VALUES (%s,'SKU-A',7)", (_d(0),))
        _run(client, auth_headers, source["id"])
        assert query("SELECT id FROM scheduled_jobs WHERE tenant_id=%s", (tid,)) == []

    def test_a_scheduled_run_trains_on_the_synced_dataset_not_a_new_copy(
            self, client, auth_headers, test_tenant, source):
        from backend.sessions import retrain_service
        tid = test_tenant["id"]
        _create(client, auth_headers, source["id"])
        dataset_id = _sync_row(tid, source["id"])["dataset_id"]
        before = query_one("SELECT COUNT(*) AS n FROM datasets WHERE tenant_id=%s", (tid,))["n"]
        got, fresh = retrain_service._current_dataset(
            tid, "sched-x", {"dataset_id": dataset_id}, "usr_test")
        assert (got, fresh) == (dataset_id, None)
        assert query_one("SELECT COUNT(*) AS n FROM datasets WHERE tenant_id=%s",
                         (tid,))["n"] == before


class TestWindowedSql:
    @pytest.mark.parametrize("engine,expected", [
        ("postgresql", 'SELECT * FROM (SELECT 1) AS q WHERE q."Fecha" >= \'2026-10-01\''),
        ("mysql", "SELECT * FROM (SELECT 1) AS q WHERE q.`Fecha` >= '2026-10-01'"),
        ("mssql", "SELECT * FROM (SELECT 1) AS q WHERE q.[Fecha] >= '20261001'"),
        ("oracle", 'SELECT * FROM (SELECT 1) q WHERE q."Fecha" >= DATE \'2026-10-01\''),
    ])
    def test_each_engine_gets_its_own_spelling(self, engine, expected):
        from backend.datasources.service import windowed_sql
        assert windowed_sql(engine, "SELECT 1;", "Fecha", "2026-10-01") == expected

    def test_only_an_iso_date_is_ever_put_in_the_statement(self):
        from backend.datasources.service import windowed_sql
        with pytest.raises(ValueError):
            windowed_sql("postgresql", "SELECT 1", "fecha", "2026-10-01' OR '1'='1")
