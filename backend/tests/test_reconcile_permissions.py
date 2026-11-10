"""POST /sessions/{id}/reconcile writes `accuracy_snapshots`, so it is a write.

It used to depend on `get_current_user` alone, and the write-guard audit
excused it as "recomputes a hierarchy total and returns it" — which is not what
it does: it upserts one snapshot per (sku, date) that every reader of
/accuracy then sees. A viewer could therefore rewrite the tenant's recorded
forecast accuracy. Permission pair: the viewer is refused and nothing is
written; the analyst succeeds and the rows land.
"""
from backend.db.connection import query

ACTUALS_CSV = b"date,sku,actual\n2023-04-01,SKU_001,50\n2023-04-02,SKU_001,60\n"


def _post(client, sid, headers):
    return client.post(
        f"/api/v1/sessions/{sid}/reconcile?sku_col=sku",
        files={"file": ("actuals.csv", ACTUALS_CSV, "text/csv")},
        headers=headers,
    )


def _snapshots(sid):
    return query(
        "SELECT sku, date::text AS date, actual FROM accuracy_snapshots "
        "WHERE session_id = %s ORDER BY date",
        (sid,),
    )


class TestReconcileIsAWrite:
    def test_viewer_is_refused_and_nothing_is_written(
        self, client, completed_session, viewer_headers,
    ):
        sid = completed_session["id"]
        r = _post(client, sid, viewer_headers)
        assert r.status_code == 403, r.text
        assert _snapshots(sid) == []

    def test_analyst_writes_the_snapshots(
        self, client, completed_session, analyst_headers,
    ):
        sid = completed_session["id"]
        r = _post(client, sid, analyst_headers)
        assert r.status_code == 200, r.text
        assert r.json()["data"]["matched_rows"] == 2
        rows = _snapshots(sid)
        assert [(x["sku"], x["date"], x["actual"]) for x in rows] == [
            ("SKU_001", "2023-04-01", 50.0),
            ("SKU_001", "2023-04-02", 60.0),
        ]
