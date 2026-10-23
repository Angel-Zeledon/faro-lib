"""The sync overview: one answer to "is my stock current, and is anything waiting
for me?", and the cadence that decides when a file source counts as late."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from backend.db.connection import execute, query, query_one
from backend.errors import AppError
from backend.file_drop import service
from backend.inventory_sync import health, profiles, scheduler
from backend.tests.test_file_drop_stock import BASE, _loaded, stock_drop  # noqa: F401
from backend.tests.test_inventory_sync import _booted  # noqa: F401

URL = "/api/v1/inventory-sync/overview"


def _kinds(ov):
    return [a["kind"] for a in ov["attention"]]


class TestOverview:
    def test_a_company_with_no_sync_says_none(self, test_tenant):
        ov = health.overview(test_tenant["id"])
        assert ov["state"] == "none" and ov["attention"] == [] and ov["sources"] == []

    def test_a_stock_source_with_no_file_yet_is_waiting_not_broken(self, stock_drop):
        ov = health.overview(stock_drop.tid)
        assert ov["sources"][0]["state"] == "waiting_first_file" and ov["attention"] == []
        assert ov["state"] == "waiting"

    def test_a_first_file_asks_for_a_person(self, stock_drop):
        d = stock_drop
        d.put("stock_1.csv", BASE)
        d.settle()
        ov = health.overview(d.tid)
        assert ov["state"] == "attention" and ov["sources"][0]["state"] == "needs_confirmation"
        a = ov["attention"][0]
        assert a["kind"] == "held_file" and a["code"] == "file_drop_stock_needs_confirmation"
        assert a["file_id"] == d.held()[0]["id"] and a["source_id"] == d.src["id"] and a["file_name"] == "stock_1.csv"
        assert "analysis" not in a["params"]                     # the large proposal stays on the file

    def test_after_confirming_it_is_fresh_and_reports_the_last_run_and_the_files(self, stock_drop):
        d = _loaded(stock_drop)
        ov = health.overview(d.tid)
        assert ov["state"] == "fresh" and ov["attention"] == [] and ov["data_as_of"]
        s = ov["sources"][0]
        assert s["origin"] == "file_drop" and s["origin_name"] == d.src["name"] and s["state"] == "fresh"
        assert s["last_run"]["status"] == "success" and s["last_run"]["created"] == 24
        assert s["files_7d"] == {"applied": 1}
        assert s["expected_minutes"] == 1440

    def test_a_braked_sync_is_critical_and_the_held_file_is_listed_with_it(self, stock_drop):
        d = _loaded(stock_drop)
        d.put("stock_2.csv", "\n".join(BASE.splitlines()[:6]) + "\n")
        d.settle()
        ov = health.overview(d.tid)
        assert ov["state"] == "blocked"
        kinds = _kinds(ov)
        assert kinds.index("sync_blocked") < kinds.index("held_file")        # worst first
        blocked = [a for a in ov["attention"] if a["kind"] == "sync_blocked"][0]
        assert blocked["severity"] == "critical" and blocked["code"].startswith("brake_") and blocked["origin"] == "file_drop"
        held = [a for a in ov["attention"] if a["kind"] == "held_file"][0]
        assert held["code"] == "file_drop_stock_braked"
        assert held["params"]["brake"].startswith("brake_")       # the screen names the brake
        d.confirm(file=d.held()[0])                                          # the person overrides
        assert health.overview(d.tid)["state"] == "fresh"

    def test_rows_refused_by_the_last_run_are_reported_without_alarm(self, stock_drop):
        d = _loaded(stock_drop)
        d.put("stock_2.csv", BASE + "BAD1;Norte;abc;1,5\nBAD2;Norte;n/a;1,5\n")
        d.settle()
        ov = health.overview(d.tid)
        info = [a for a in ov["attention"] if a["kind"] == "rows_rejected"][0]
        assert info["severity"] == "info" and info["count"] == 2 and "not_a_number" in info["codes"]
        assert ov["state"] == "fresh"                      # information is not an alarm

    def test_a_source_that_cannot_be_reached_is_listed(self, stock_drop):
        d = _loaded(stock_drop)
        execute("UPDATE file_drop_sources SET status = 'blocked', last_error_code = 'file_drop_auth_failed' WHERE id = %s",
                (d.src["id"],))
        ov = health.overview(d.tid)
        err = [a for a in ov["attention"] if a["kind"] == "source_error"][0]
        assert err["severity"] == "critical" and err["code"] == "file_drop_auth_failed" and ov["state"] == "blocked"

    def test_a_database_sync_and_a_push_sync_are_named_by_where_they_come_from(self, test_tenant):
        tid = test_tenant["id"]
        push = profiles.create(tid, "usr_test", {"name": "ERP push", "source_kind": "push",
                                                 "mapping": {"sku": "code", "current_stock": "qty"}})
        ov = health.overview(tid)
        assert [s["origin"] for s in ov["sources"]] == ["push"] and ov["sources"][0]["id"] == push["id"]

    def test_another_company_sees_nothing_of_it(self, stock_drop):
        from backend.tenants.service import create_tenant
        d = _loaded(stock_drop)
        assert health.overview(create_tenant("Other")["id"])["state"] == "none"
        assert health.overview(d.tid)["state"] == "fresh"


class TestCadence:
    """A daily file must not read as late after two hours."""

    def _age(self, d, hours):
        pid = d.source()["sync_profile_id"]
        ago = datetime.now(timezone.utc) - timedelta(hours=hours)
        execute("UPDATE inventory_sync_profiles SET data_as_of = %s, last_success_at = %s WHERE id = %s", (ago, ago, pid))
        return pid

    def test_the_profile_inherits_the_cadence_the_company_declared(self, stock_drop):
        d = _loaded(stock_drop)
        assert query_one("SELECT interval_minutes FROM inventory_sync_profiles WHERE id = %s",
                         (d.source()["sync_profile_id"],))["interval_minutes"] == 1440

    def test_a_daily_file_is_fresh_a_day_later_and_late_after_two(self, stock_drop):
        d = _loaded(stock_drop)
        self._age(d, 23)
        assert health.overview(d.tid)["sources"][0]["state"] == "fresh"
        self._age(d, 47)
        assert health.overview(d.tid)["sources"][0]["state"] == "fresh"
        self._age(d, 50)
        ov = health.overview(d.tid)
        assert ov["sources"][0]["state"] == "stale" and "stale" in _kinds(ov) and ov["state"] == "attention"

    def test_the_stale_alert_waits_for_twice_the_expected_cadence(self, stock_drop):
        d = _loaded(stock_drop)
        pid = self._age(d, 30)
        assert scheduler.alert_stale() == 0 or query_one(
            "SELECT stale_alerted_at FROM inventory_sync_profiles WHERE id = %s", (pid,))["stale_alerted_at"] is None
        self._age(d, 50)
        scheduler.alert_stale()
        assert query_one("SELECT stale_alerted_at FROM inventory_sync_profiles WHERE id = %s",
                         (pid,))["stale_alerted_at"] is not None

    def test_changing_the_expected_cadence_changes_the_profile(self, stock_drop):
        d = _loaded(stock_drop)
        service.update_source(d.tid, d.src["id"], {"expected_minutes": 60})
        assert d.source()["expected_minutes"] == 60
        assert query_one("SELECT interval_minutes FROM inventory_sync_profiles WHERE id = %s",
                         (d.source()["sync_profile_id"],))["interval_minutes"] == 60

    @pytest.mark.parametrize("value", [0, 4, 10081, "abc", -5])
    def test_a_cadence_out_of_range_is_refused_and_changes_nothing(self, stock_drop, value):
        d = _loaded(stock_drop)
        with pytest.raises(AppError) as e:
            service.update_source(d.tid, d.src["id"], {"expected_minutes": value})
        assert e.value.code == "file_drop_config_invalid" and d.source()["expected_minutes"] == 1440


class TestApi:
    def test_everyone_signed_in_reads_it_and_it_never_503s(self, client, viewer_headers, auth_headers, stock_drop):
        d = _loaded(stock_drop)
        d.put("stock_2.csv", "\n".join(BASE.splitlines()[:6]) + "\n")
        d.settle()                                                   # braked: critical
        for h in (viewer_headers, auth_headers):
            r = client.get(URL, headers=h)
            assert r.status_code == 200, r.text
            assert r.json()["data"]["state"] == "blocked"

    def test_it_needs_a_login(self, client):
        assert client.get(URL).status_code in (401, 403)
