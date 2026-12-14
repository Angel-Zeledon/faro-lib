"""'1.250' in sales: the gate asks from the file as written, the answer is kept on the
dataset and the runner applies it (ingestion audit t4)."""
from datetime import date, timedelta
from uuid import uuid4

import pandas as pd

from backend.db.connection import query_one
from backend.workers import runner

HEADER = "sku,fecha,cantidad\n"


def _csv() -> bytes:
    vals = ["1.250", "980", "12.500"]
    rows = [f"{s},{(date(2025, 1, 1) + timedelta(days=i)).isoformat()},{vals[(i + k) % 3]}"
            for k, s in enumerate(("A", "B", "C")) for i in range(60)]
    return (HEADER + "\n".join(rows) + "\n").encode()


def _session(client, headers, dataset_id=None):
    if dataset_id is None:
        ds = client.post("/api/v1/datasets",
                         files={"file": (f"dot-{uuid4().hex[:6]}.csv", _csv(), "text/csv")}, headers=headers)
        assert ds.status_code == 201, ds.text
        dataset_id = ds.json()["data"]["id"]
    sid = client.post("/api/v1/sessions", json={"name": f"dot-{uuid4().hex[:6]}"},
                      headers=headers).json()["data"]["id"]
    assert client.post(f"/api/v1/sessions/{sid}/dataset", json={"dataset_id": dataset_id},
                       headers=headers).status_code == 200
    return sid, dataset_id


def test_gate_asks_even_though_pandas_read_a_number(client, auth_headers):
    sid, _ = _session(client, auth_headers)
    data = client.get(f"/api/v1/sessions/{sid}/data-gate", headers=auth_headers).json()["data"]
    issue = next(i for i in data["issues"] if i["type"] == "ambiguous_dot_thousands")
    assert {o["code"] for o in issue["remediations"]} == {
        "separator_dot_is_thousands", "separator_dot_is_decimal"}


def test_the_answer_is_kept_on_the_dataset_and_reused_by_the_next_session(client, auth_headers, test_tenant):
    sid, ds_id = _session(client, auth_headers)
    r = client.post(f"/api/v1/sessions/{sid}/configure/remediations",
                    json={"remediations": {"ambiguous_dot_thousands": "separator_dot_is_thousands"}},
                    headers=auth_headers)
    assert r.status_code == 200, r.text
    assert "ambiguous_dot_thousands" not in r.json()["data"]["unresolved"]
    stored = query_one("SELECT format_answers FROM datasets WHERE id=%s", (ds_id,))["format_answers"]
    assert stored == {"ambiguous_dot_thousands": "separator_dot_is_thousands"}

    sid2, _ = _session(client, auth_headers, dataset_id=ds_id)        # a later load of the same source
    gate = client.get(f"/api/v1/sessions/{sid2}/data-gate", headers=auth_headers).json()["data"]
    assert "ambiguous_dot_thousands" not in gate["unresolved"]
    assert gate["chosen_remediations"]["ambiguous_dot_thousands"] == "separator_dot_is_thousands"
    cfg = runner.build_engine_config(test_tenant["id"], sid2)
    assert cfg["_remediations"]["ambiguous_dot_thousands"] == "separator_dot_is_thousands"


def test_runner_reads_the_dot_as_thousands_when_told(tmp_path):
    p = tmp_path / "s.csv"
    p.write_bytes(_csv())
    df = pd.read_csv(p)                                    # what the loader hands over: 1.25 / 980 / 12.5
    assert sorted(df["cantidad"].unique()) == [1.25, 12.5, 980.0]
    out = runner._apply_dot_thousands(df, "cantidad", str(p), "separator_dot_is_thousands")
    assert sorted(out["cantidad"].unique()) == [980, 1250, 12500]
    same = runner._apply_dot_thousands(df, "cantidad", str(p), "separator_dot_is_decimal")
    assert sorted(same["cantidad"].unique()) == [1.25, 12.5, 980.0]


def test_runner_touches_only_dot_thousands_cells_and_refuses_a_mixed_column(tmp_path):
    p = tmp_path / "mixed.csv"
    p.write_text("sku,fecha,cantidad\nA,2025-01-01,3.50\nA,2025-01-02,1.250\n", encoding="utf-8")
    df = pd.read_csv(p)
    notes = []
    out = runner._apply_dot_thousands(df, "cantidad", str(p), "separator_dot_is_thousands", notes)
    assert sorted(out["cantidad"]) == sorted(df["cantidad"])          # refused: 3.50 is a decimal
    assert any(n["error_id"] == "PREP_NUMBER_FORMAT_DOT_THOUSANDS_REFUSED" for n in notes)
    q = tmp_path / "plain.csv"
    q.write_text("sku,fecha,cantidad\nA,2025-01-01,980\nA,2025-01-02,1.250\n", encoding="utf-8")
    d2 = pd.read_csv(q)
    o2 = runner._apply_dot_thousands(d2, "cantidad", str(q), "separator_dot_is_thousands")
    assert sorted(o2["cantidad"]) == [980, 1250]
