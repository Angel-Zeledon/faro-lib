"""The morning routine: a scheduled run pulls what arrived overnight BEFORE it
decides whether there is anything new to train on (2026-11-03).

Stock pickups of the company are woken to run now; the sales pickups that feed
the run's own dataset are checked synchronously; a pickup that cannot run never
fails the training. Assertions read the database."""
from uuid import uuid4

from backend.db.connection import execute, query_one


def _source(tid, *, target_kind, dataset_id=None, next_in_minutes=60, enabled=True):
    sid = f"fd_{uuid4().hex[:8]}"
    execute(
        "INSERT INTO file_drop_sources (id, tenant_id, name, kind, config, target_kind, "
        "target_dataset_id, enabled, next_run_at) "
        "VALUES (%s,%s,%s,'sftp','{}'::jsonb,%s,%s,%s, NOW() + make_interval(mins => %s))",
        (sid, tid, f"src-{sid}", target_kind, dataset_id, enabled, next_in_minutes))
    return sid


def _due_now(sid):
    return query_one("SELECT next_run_at <= NOW() AS due FROM file_drop_sources WHERE id=%s",
                     (sid,))["due"]


def test_sales_pickups_of_this_dataset_are_checked_and_stock_is_woken(test_tenant, monkeypatch):
    from backend.file_drop import service as drop_svc
    from backend.sessions import retrain_service
    tid = test_tenant["id"]
    mine = _source(tid, target_kind="dataset", dataset_id="ds_mine")
    other = _source(tid, target_kind="dataset", dataset_id="ds_other")
    stock = _source(tid, target_kind="stock")
    checked = []
    monkeypatch.setattr(drop_svc, "check_now",
                        lambda t, s: checked.append(s) or {"applied": 1})

    out = retrain_service.pull_fresh_data(tid, "ds_mine")

    assert checked == [mine]                       # only the pickup feeding this run
    assert out == {"stock_woken": 1, "sales_checked": 1, "sales_applied": 1}
    assert _due_now(stock)                          # stock pickup runs now
    assert not _due_now(other)                      # untouched


def test_a_pickup_that_cannot_run_does_not_stop_the_routine(test_tenant, monkeypatch):
    from backend.file_drop import service as drop_svc
    from backend.sessions import retrain_service
    tid = test_tenant["id"]
    _source(tid, target_kind="dataset", dataset_id="ds_mine")

    def boom(t, s):
        raise RuntimeError("server down")
    monkeypatch.setattr(drop_svc, "check_now", boom)

    out = retrain_service.pull_fresh_data(tid, "ds_mine")
    assert out["sales_checked"] == 0


def test_a_disabled_pickup_and_another_company_are_left_alone(test_tenant, monkeypatch):
    from backend.file_drop import service as drop_svc
    from backend.sessions import retrain_service
    tid = test_tenant["id"]
    off = _source(tid, target_kind="stock", enabled=False)
    calls = []
    monkeypatch.setattr(drop_svc, "check_now", lambda t, s: calls.append(s) or {})
    retrain_service.pull_fresh_data("ten_someone_else", "ds_mine")
    retrain_service.pull_fresh_data(tid, None)
    assert calls == []
    assert not _due_now(off)


def test_the_scheduled_run_pulls_before_it_decides(test_tenant, monkeypatch, tmp_path):
    """The order is the point: the pull happens before the 'anything new?' check."""
    from backend.sessions import retrain_service
    order = []
    monkeypatch.setattr(retrain_service, "pull_fresh_data",
                        lambda t, d: order.append("pull") or {"stock_woken": 0, "sales_checked": 0, "sales_applied": 0})
    real = retrain_service.dataset_content_hash
    monkeypatch.setattr(retrain_service, "dataset_content_hash",
                        lambda t, d: order.append("hash") or real(t, d))
    monkeypatch.setattr(retrain_service, "_template",
                        lambda t, s: {"id": s, "dataset_id": "ds_x"})
    monkeypatch.setattr(retrain_service, "_current_dataset", lambda *a: ("ds_x", None))
    monkeypatch.setattr(retrain_service, "in_flight_session", lambda *a: None)
    monkeypatch.setattr(retrain_service, "last_successful_hash", lambda *a: object())
    monkeypatch.setattr(retrain_service, "retrain_mode", lambda *a: "refit")
    try:
        retrain_service._launch(test_tenant["id"], "sched_x", "sess_x", "scheduler")
    except Exception:
        pass  # whatever happens after the decision is not this test's business
    assert order[:2] == ["pull", "hash"]
