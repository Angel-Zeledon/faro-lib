"""Reading a large file takes minutes, and the browser's request can be dropped
while the backend keeps working (2026-11-03: a 1.3 M-row daily file took 48 s
in production; the proxy gave up at 30 s and the screen said the upload failed).
A retry started meanwhile, or a second tab, runs the same inspection. Whichever
finishes second used to answer 500 "Invalid state transition: INSPECTED →
INSPECTED" after redoing all the work, because it decided on the status it read
when it STARTED. These pin that the second reading succeeds and leaves the
session where the first one put it."""
from backend.db.connection import query_one


def _attach(client, auth_headers, sid, dataset_id):
    r = client.post(f"/api/v1/sessions/{sid}/dataset", json={"dataset_id": dataset_id}, headers=auth_headers)
    assert r.status_code == 200, r.text


def _status(tenant_id, sid):
    row = query_one("SELECT status FROM sessions WHERE id = %s AND tenant_id = %s", (sid, tenant_id))
    assert row is not None
    return row["status"]


def test_a_reading_that_finishes_second_does_not_fail(
    client, auth_headers, test_session, uploaded_dataset, test_tenant, monkeypatch,
):
    sid = test_session["id"]
    _attach(client, auth_headers, sid, uploaded_dataset["id"])
    assert _status(test_tenant["id"], sid) == "DATASET_LOADED"

    # While this reading runs, another reading of the same session finishes
    # first and moves it to INSPECTED: the race, made deterministic.
    from backend.sessions import service as session_svc
    import backend.dataframes.guided as guided

    real = guided.analyze_file

    def other_reading_finishes_first(*a, **k):
        session_svc.transition(test_tenant["id"], sid, "INSPECTED", "columns")
        return real(*a, **k)

    monkeypatch.setattr(guided, "analyze_file", other_reading_finishes_first)

    r = client.get(f"/api/v1/sessions/{sid}/inspect", headers=auth_headers)
    assert r.status_code == 200, r.text
    assert r.json()["data"]["profile"], "the reading's result is returned"
    assert _status(test_tenant["id"], sid) == "INSPECTED"
    again = client.get(f"/api/v1/sessions/{sid}/inspect", headers=auth_headers)
    assert again.status_code == 200, again.text
    assert _status(test_tenant["id"], sid) == "INSPECTED"


def test_reading_an_already_inspected_session_again_succeeds(
    client, auth_headers, test_session, uploaded_dataset, test_tenant,
):
    sid = test_session["id"]
    _attach(client, auth_headers, sid, uploaded_dataset["id"])
    first = client.get(f"/api/v1/sessions/{sid}/inspect", headers=auth_headers)
    assert first.status_code == 200, first.text
    assert _status(test_tenant["id"], sid) == "INSPECTED"
    second = client.get(f"/api/v1/sessions/{sid}/inspect", headers=auth_headers)
    assert second.status_code == 200, second.text
    assert _status(test_tenant["id"], sid) == "INSPECTED"
