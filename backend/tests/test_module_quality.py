"""Optional module `quality`: routes, isolation, and the analysis on data with a known answer."""
import io
import json

import numpy as np
import pytest

from backend.db.connection import execute, query, query_one

MOD = "/api/v1/modules/quality"
Q = "/api/v1/quality"


def make_csv(n=420, seed=2, bad_rows=0) -> bytes:
    """Scrap rises 3 points above 190 degrees; lot L07 adds 2.5. Humidity is noise."""
    rng = np.random.default_rng(seed)
    temp = rng.normal(185, 5, n)
    hum = rng.normal(50, 10, n)
    speed = rng.normal(100, 8, n)
    lots = [f"L{(i * 10 // n) + 1:02d}" for i in range(n)]
    scrap = 2.0 + 3.0 * (temp > 190) + 2.5 * np.array([lot == "L07" for lot in lots]) + rng.normal(0, 0.4, n)
    scrap = np.clip(scrap, 0, 100)
    lines = ["timestamp,line,product,raw_lot,input_units,scrap_units,temperature,humidity,line_speed"]
    for i in range(n):
        ts = f"2026-03-{1 + (i // 24) % 28:02d}T{i % 24:02d}:{(i * 7) % 60:02d}:00Z"
        lines.append(f"{ts},{'A' if i % 2 else 'B'},WIDGET,{lots[i]},1000,{1000 * scrap[i] / 100:.2f},"
                     f"{temp[i]:.2f},{hum[i]:.2f},{speed[i]:.2f}")
    for k in range(bad_rows):
        lines.append(f"not-a-date,A,WIDGET,L01,1000,10,180,50,100")
    return ("\n".join(lines) + "\n").encode()


MAPPING = {"timestamp": "timestamp", "line": "line", "product": "product", "lot": "raw_lot",
           "qty_in": "input_units", "qty_scrap": "scrap_units"}


def switch(client, headers, on=True):
    r = client.put(MOD, json={"enabled": on}, headers=headers)
    assert r.status_code == 200, r.text


def upload(client, headers, content, mapping=MAPPING, name="Line 1"):
    return client.post(f"{Q}/datasets", headers=headers,
                       files={"file": ("runs.csv", io.BytesIO(content), "text/csv")},
                       data={"name": name, "mapping": json.dumps(mapping)})


def count(table, tid):
    return query_one(f"SELECT COUNT(*) AS n FROM {table} WHERE tenant_id=%s", (tid,))["n"]


@pytest.fixture
def on(client, auth_headers):
    switch(client, auth_headers)


def test_module_off_answers_409_and_writes_nothing(client, auth_headers, analyst_headers, test_tenant):
    tid = test_tenant["id"]
    r = client.get(f"{Q}/datasets", headers=analyst_headers)
    assert r.status_code == 409 and r.json()["error_code"] == "module_not_enabled"
    assert upload(client, analyst_headers, make_csv(40)).status_code == 409
    assert client.post(f"{Q}/preview", headers=analyst_headers,
                       files={"file": ("r.csv", io.BytesIO(make_csv(40)), "text/csv")}).status_code == 409
    assert client.post(f"{Q}/datasets/qd_x/analyze", headers=analyst_headers).status_code == 409
    assert count("quality_datasets", tid) == 0 and count("quality_runs", tid) == 0


def test_viewer_cannot_import_analyse_or_delete_and_state_is_unchanged(client, auth_headers, viewer_headers,
                                                                       analyst_headers, test_tenant, on):
    tid = test_tenant["id"]
    assert upload(client, viewer_headers, make_csv(40)).status_code == 403
    assert count("quality_datasets", tid) == 0
    ds = upload(client, analyst_headers, make_csv(60)).json()["data"]["id"]
    assert client.post(f"{Q}/datasets/{ds}/analyze", headers=viewer_headers).status_code == 403
    assert client.delete(f"{Q}/datasets/{ds}", headers=viewer_headers).status_code == 403
    assert client.patch(f"{Q}/datasets/{ds}/settings", json={"target_scrap_pct": 3}, headers=viewer_headers).status_code == 403
    assert count("quality_datasets", tid) == 1
    assert query_one("SELECT target_scrap_pct FROM quality_datasets WHERE id=%s", (ds,))["target_scrap_pct"] is None
    assert client.get(f"{Q}/datasets", headers=viewer_headers).status_code == 200


def test_preview_guesses_the_mapping_from_the_headers(client, analyst_headers, on):
    r = client.post(f"{Q}/preview", headers=analyst_headers,
                    files={"file": ("r.csv", io.BytesIO(make_csv(40)), "text/csv")})
    assert r.status_code == 200, r.text
    m = r.json()["data"]["suggested_mapping"]
    assert m["timestamp"] == "timestamp" and m["line"] == "line" and m["product"] == "product"
    assert m["lot"] == "raw_lot"
    assert set(m["parameters"]) == {"temperature", "humidity", "line_speed"}


def test_import_stores_runs_and_counts_what_it_rejected(client, analyst_headers, test_tenant, on):
    tid = test_tenant["id"]
    r = upload(client, analyst_headers, make_csv(60, bad_rows=3))
    assert r.status_code == 201, r.text
    d = r.json()["data"]
    assert d["run_count"] == 60 and d["rejected"] == {"bad_timestamp": 3}
    assert sorted(d["parameters"]) == ["humidity", "line_speed", "temperature"]
    assert count("quality_runs", tid) == 60
    row = query_one("SELECT params, lot, sku FROM quality_runs WHERE tenant_id=%s ORDER BY run_ts LIMIT 1", (tid,))
    assert set(row["params"]) == {"temperature", "humidity", "line_speed"} and row["sku"] == "WIDGET"
    ev = query("SELECT action FROM activity_logs WHERE tenant_id=%s AND action='quality.dataset_imported'", (tid,))
    assert len(ev) == 1


def test_a_bad_mapping_is_refused_with_a_code_and_stores_nothing(client, analyst_headers, test_tenant, on):
    tid = test_tenant["id"]
    for mp, field, problem in [
        ({**MAPPING, "timestamp": None}, "timestamp", "required"),
        ({**MAPPING, "lot": "nope"}, "lot", "unknown_column"),
        ({"timestamp": "timestamp", "qty_in": "input_units"}, "scrap", "scrap_source_missing"),
        ({**MAPPING, "lot": "line"}, "lot", "column_reused"),
    ]:
        r = upload(client, analyst_headers, make_csv(40), mapping=mp)
        assert r.status_code == 422, r.text
        e = r.json()
        assert e["error_code"] == "quality_mapping_invalid" and e["error_params"]["field"] == field and e["error_params"]["problem"] == problem
    assert count("quality_datasets", tid) == 0 and count("quality_runs", tid) == 0


def test_waste_pct_column_and_output_quantity_are_accepted(client, analyst_headers, on):
    csv = b"ts,in,out,temp\n" + b"".join(
        f"2026-03-01T{h:02d}:00:00Z,100,{96 - (h % 3)},{180 + h}\n".encode() for h in range(24))
    r = upload(client, analyst_headers, csv, mapping={"timestamp": "ts", "qty_in": "in", "qty_out": "out"})
    assert r.status_code == 201, r.text
    ds = r.json()["data"]["id"]
    pct = query("SELECT scrap_pct, qty_scrap FROM quality_runs WHERE dataset_id=%s ORDER BY run_ts", (ds,))
    assert pct[0]["scrap_pct"] == pytest.approx(4.0) and pct[0]["qty_scrap"] == pytest.approx(4.0)
    csv2 = b"ts,w,temp\n" + b"".join(f"2026-03-01T{h:02d}:00:00Z,{2 + h % 3}%,{180 + h}\n".encode() for h in range(24))
    r = upload(client, analyst_headers, csv2, mapping={"timestamp": "ts", "waste_pct": "w"})
    assert r.status_code == 201, r.text
    row = query_one("SELECT scrap_pct, qty_in, qty_scrap FROM quality_runs WHERE dataset_id=%s ORDER BY run_ts LIMIT 1",
                    (r.json()["data"]["id"],))
    assert row["scrap_pct"] == pytest.approx(2.0) and row["qty_in"] is None and row["qty_scrap"] is None


def test_analysis_finds_the_temperature_threshold_and_the_bad_lot(client, analyst_headers, viewer_headers,
                                                                   test_tenant, on):
    tid = test_tenant["id"]
    execute("INSERT INTO inventory_stock (tenant_id, sku, current_stock, unit_cost) VALUES (%s,'WIDGET',0,2.0)", (tid,))
    ds = upload(client, analyst_headers, make_csv()).json()["data"]["id"]
    r = client.post(f"{Q}/datasets/{ds}/analyze", headers=analyst_headers)
    assert r.status_code == 200, r.text
    stored = query_one("SELECT status, result FROM quality_analyses WHERE dataset_id=%s", (ds,))
    assert stored["status"] == "ok"
    res = stored["result"]
    assert res["model"]["reliable"] and res["model"]["kind"] == "gradient_boosting"
    top = res["influence"][0]
    assert top["parameter"] == "temperature" and abs(top["effect"]["threshold"] - 190) < 1.5
    assert {x["lot"] for x in res["lots"]["lots"] if x["significant"] and x["worse"]} == {"L07"}
    codes = [x["code"] for x in res["recommendations"]]
    assert "threshold_effect" in codes and "lot_effect" in codes
    total = res["waste"]["total"]
    runs = query("SELECT qty_scrap FROM quality_runs WHERE dataset_id=%s", (ds,))
    assert total["qty_scrap"] == pytest.approx(sum(x["qty_scrap"] for x in runs))
    assert total["cost_of_waste"] == pytest.approx(2.0 * total["qty_scrap"])
    # A viewer reads the analysis but cannot rerun it.
    assert client.get(f"{Q}/datasets/{ds}/analysis", headers=viewer_headers).json()["data"]["result"]["model"]["reliable"]


def test_too_few_runs_is_refused_with_a_code_and_the_refusal_is_stored(client, analyst_headers, on):
    ds = upload(client, analyst_headers, make_csv(12)).json()["data"]["id"]
    r = client.post(f"{Q}/datasets/{ds}/analyze", headers=analyst_headers)
    assert r.status_code == 422
    e = r.json()
    assert e["error_code"] == "quality_too_few_runs" and e["error_params"]["runs"] == 12
    row = query_one("SELECT status, refusal_code, result FROM quality_analyses WHERE dataset_id=%s", (ds,))
    assert row["status"] == "refused" and row["refusal_code"] == "quality_too_few_runs" and row["result"] is None


def test_bell_gets_one_warning_for_new_deviations_and_none_when_nothing_is_new(client, analyst_headers, test_tenant, on):
    tid = test_tenant["id"]
    ds = upload(client, analyst_headers, make_csv()).json()["data"]["id"]
    client.patch(f"{Q}/datasets/{ds}/settings", json={"target_scrap_pct": 3.0}, headers=analyst_headers)
    # Make the newest runs hot so predicted scrap is above the target.
    last = query("SELECT id, params FROM quality_runs WHERE dataset_id=%s ORDER BY run_ts DESC LIMIT 5", (ds,))
    for row in last:
        execute("UPDATE quality_runs SET params = jsonb_set(params, '{temperature}', '205') WHERE id=%s", (row["id"],))
    assert client.post(f"{Q}/datasets/{ds}/analyze", headers=analyst_headers).status_code == 200
    ev = query("SELECT context FROM activity_logs WHERE tenant_id=%s AND action='quality.deviations_found'", (tid,))
    assert len(ev) == 1
    ctx = ev[0]["context"]
    assert ctx["severity"] == "warning" and ctx["reason"] == "quality_runs_off_limits" and ctx["deviations"] >= 1
    assert client.post(f"{Q}/datasets/{ds}/analyze", headers=analyst_headers).status_code == 200
    assert len(query("SELECT 1 FROM activity_logs WHERE tenant_id=%s AND action='quality.deviations_found'", (tid,))) == 1
    # No e-mail went out: the module has no e-mail path at all.
    assert not query("SELECT 1 FROM activity_logs WHERE tenant_id=%s AND action LIKE '%%email%%'", (tid,))


def test_material_impact_reads_the_bom_and_changes_nothing(client, analyst_headers, test_tenant, on):
    tid = test_tenant["id"]
    execute("INSERT INTO inventory_stock (tenant_id, sku, current_stock) VALUES (%s,'RESIN',500)", (tid,))
    execute("INSERT INTO bom_items (tenant_id, parent_sku, child_sku, quantity) VALUES (%s,'WIDGET','RESIN',0.5)", (tid,))
    ds = upload(client, analyst_headers, make_csv()).json()["data"]["id"]
    client.post(f"{Q}/datasets/{ds}/analyze", headers=analyst_headers)
    before = query("SELECT sku, current_stock FROM inventory_stock WHERE tenant_id=%s ORDER BY sku", (tid,))
    r = client.get(f"{Q}/datasets/{ds}/material-impact", headers=analyst_headers)
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    assert d["available"] and d["items"][0]["sku"] == "WIDGET" and d["items"][0]["has_bom"]
    m = d["items"][0]["materials"][0]
    assert m["sku"] == "RESIN" and m["scrap_qty_per_run"] == pytest.approx(0.5 * d["items"][0]["scrap_units_per_run"])
    assert query("SELECT sku, current_stock FROM inventory_stock WHERE tenant_id=%s ORDER BY sku", (tid,)) == before


def test_narrative_falls_back_to_the_rule_text_without_an_ai_client(client, analyst_headers, monkeypatch, on):
    ds = upload(client, analyst_headers, make_csv()).json()["data"]["id"]
    assert client.post(f"{Q}/datasets/{ds}/narrative", json={"lang": "es"}, headers=analyst_headers).status_code == 409
    client.post(f"{Q}/datasets/{ds}/analyze", headers=analyst_headers)

    def none(*a, **k):
        raise RuntimeError("no key")
    monkeypatch.setattr("backend.ai.local_llm.get_llm_client", none)
    r = client.post(f"{Q}/datasets/{ds}/narrative", json={"lang": "es"}, headers=analyst_headers)
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    assert d["source"] == "rules" and d["degraded_reason"] == "not_configured" and "temperature" in d["narrative"]
    stored = query_one("SELECT narrative, narrative_source FROM quality_analyses WHERE dataset_id=%s", (ds,))
    assert stored["narrative_source"] == "rules" and stored["narrative"] == d["narrative"]


def test_another_company_cannot_see_touch_or_analyse_a_dataset(client, analyst_headers, make_tenant_user_headers, test_tenant, on):
    ds = upload(client, analyst_headers, make_csv(60)).json()["data"]["id"]
    other, other_tid = make_tenant_user_headers(role="admin", return_tenant_id=True)
    client.put(MOD, json={"enabled": True}, headers=other)
    for method, url in [("get", f"{Q}/datasets/{ds}"), ("get", f"{Q}/datasets/{ds}/runs"),
                        ("get", f"{Q}/datasets/{ds}/analysis"), ("post", f"{Q}/datasets/{ds}/analyze"),
                        ("delete", f"{Q}/datasets/{ds}"), ("get", f"{Q}/datasets/{ds}/material-impact")]:
        r = getattr(client, method)(url, headers=other)
        assert r.status_code == 404 and r.json()["error_code"] == "quality_dataset_not_found", (method, url)
    assert client.get(f"{Q}/datasets", headers=other).json()["data"] == []
    assert query_one("SELECT COUNT(*) AS n FROM quality_datasets WHERE id=%s", (ds,))["n"] == 1


def test_delete_removes_runs_and_analysis_and_keeps_core_tables(client, analyst_headers, test_tenant, on):
    tid = test_tenant["id"]
    ds = upload(client, analyst_headers, make_csv()).json()["data"]["id"]
    client.post(f"{Q}/datasets/{ds}/analyze", headers=analyst_headers)
    assert client.delete(f"{Q}/datasets/{ds}", headers=analyst_headers).status_code == 200
    assert count("quality_datasets", tid) == 0 and count("quality_runs", tid) == 0 and count("quality_analyses", tid) == 0
    assert query_one("SELECT COUNT(*) AS n FROM activity_logs WHERE tenant_id=%s AND action='quality.dataset_deleted'", (tid,))["n"] == 1


def test_a_company_that_never_used_the_module_has_no_rows_in_its_tables(client, auth_headers, test_tenant):
    client.get("/api/v1/modules", headers=auth_headers)
    tid = test_tenant["id"]
    assert all(count(t, tid) == 0 for t in ("quality_datasets", "quality_runs", "quality_analyses"))


def test_settings_validate_and_persist(client, analyst_headers, on):
    ds = upload(client, analyst_headers, make_csv(60)).json()["data"]["id"]
    r = client.patch(f"{Q}/datasets/{ds}/settings", json={"target_scrap_pct": 3.5, "baseline_runs": 30}, headers=analyst_headers)
    assert r.status_code == 200
    row = query_one("SELECT target_scrap_pct, baseline_runs FROM quality_datasets WHERE id=%s", (ds,))
    assert row["target_scrap_pct"] == 3.5 and row["baseline_runs"] == 30
    assert client.patch(f"{Q}/datasets/{ds}/settings", json={"target_scrap_pct": 150}, headers=analyst_headers).status_code == 422


# ── Polish (2026-12-06): what a Latin American plant's export actually looks like ──

def _latam_csv(n=30) -> bytes:
    """Semicolon-separated, day-first dates, decimal commas, codes with leading zeros."""
    lines = ["fecha;linea;producto;lote;entrada;merma;temperatura"]
    for i in range(n):
        day = 1 + i % 28
        lines.append(f"{day:02d}/01/2026 {8 + i % 10:02d}:00;A;00123;000451;1000;{12 + i % 5},5;{180 + i % 7},5")
    return ("\n".join(lines) + "\n").encode()


LATAM_MAPPING = {"timestamp": "fecha", "line": "linea", "product": "producto", "lot": "lote",
                 "qty_in": "entrada", "qty_scrap": "merma", "parameters": ["temperatura"]}


def test_day_first_dates_are_read_day_first_and_no_row_is_lost(client, analyst_headers, test_tenant, on):
    r = upload(client, analyst_headers, _latam_csv(30), mapping=LATAM_MAPPING)
    assert r.status_code == 201, r.text
    ds = r.json()["data"]
    assert ds["rejected"] == {}, "every row past the 12th of the month was thrown away as an unreadable date"
    assert query_one("SELECT COUNT(*) AS n FROM quality_runs WHERE dataset_id=%s", (ds["id"],))["n"] == 30
    months = query("SELECT DISTINCT EXTRACT(MONTH FROM run_ts AT TIME ZONE 'UTC') AS m FROM quality_runs "
                   "WHERE dataset_id=%s", (ds["id"],))
    assert [int(x["m"]) for x in months] == [1], "05/01/2026 was stored as the 1st of May"
    first = query_one("SELECT run_ts AT TIME ZONE 'UTC' AS ts FROM quality_runs WHERE dataset_id=%s "
                      "ORDER BY run_ts LIMIT 1", (ds["id"],))["ts"]
    assert (first.month, first.day, first.hour) == (1, 1, 8)


def test_codes_keep_their_leading_zeros_and_decimal_commas_are_read(client, analyst_headers, test_tenant, on):
    r = upload(client, analyst_headers, _latam_csv(30), mapping=LATAM_MAPPING)
    assert r.status_code == 201, r.text
    row = query_one("SELECT sku, lot, qty_scrap, scrap_pct, params FROM quality_runs WHERE dataset_id=%s "
                    "ORDER BY run_ts LIMIT 1", (r.json()["data"]["id"],))
    assert row["sku"] == "00123" and row["lot"] == "000451", "product and lot codes lost their leading zeros"
    assert row["qty_scrap"] == pytest.approx(12.5) and row["scrap_pct"] == pytest.approx(1.25)
    assert row["params"]["temperatura"] == pytest.approx(180.5), "a decimal-comma parameter was stored as empty"


def test_preview_recognises_quantities_that_carry_their_unit(client, analyst_headers, on):
    """Plants write the unit into the header ("kg_entrada", "merma_kg"). Seen in
    production on 2026-12-06: both were offered as process PARAMETERS and the
    scrap had to be mapped by hand — a parameter equal to the scrap is leakage."""
    lines = ["fecha,linea,kg_entrada,merma_kg,unidades_salida,temperatura,tension"]
    for i in range(30):
        lines.append(f"2026-09-{1 + i % 28:02d},L1,{1000 + i},{30 + i % 7},{960 + i},{180 + i % 9},{5 + i % 3}")
    r = client.post(f"{Q}/preview", headers=analyst_headers,
                    files={"file": ("r.csv", io.BytesIO("\n".join(lines).encode()), "text/csv")})
    assert r.status_code == 200, r.text
    m = r.json()["data"]["suggested_mapping"]
    assert (m["qty_in"], m["qty_scrap"], m["qty_out"]) == ("kg_entrada", "merma_kg", "unidades_salida")
    assert m["parameters"] == ["temperatura", "tension"]


def test_preview_offers_decimal_comma_columns_as_numbers(client, analyst_headers, on):
    r = client.post(f"{Q}/preview", headers=analyst_headers,
                    files={"file": ("r.csv", io.BytesIO(_latam_csv(30)), "text/csv")})
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    assert "temperatura" in d["numeric_columns"] and d["suggested_mapping"]["parameters"] == ["temperatura"]
    assert d["suggested_mapping"]["qty_scrap"] == "merma"
    assert d["sample"][0]["producto"] == "00123", "the preview showed a code other than the one in the file"


def test_a_blank_code_cell_is_empty_not_nan_and_numeric_codes_get_no_decimal(client, analyst_headers, test_tenant, on):
    lines = ["timestamp,line,product,lot,qty_in,qty_scrap,temp"]
    for i in range(30):
        line = "" if i == 0 else str(1 + i % 2)
        product = "" if i == 1 else "1001"
        lot = "" if i == 2 else "451"
        lines.append(f"2026-03-01T{i % 24:02d}:{i:02d}:00Z,{line},{product},{lot},1000,10,{180 + i}")
    r = upload(client, analyst_headers, ("\n".join(lines) + "\n").encode(),
               mapping={"timestamp": "timestamp", "line": "line", "product": "product", "lot": "lot",
                        "qty_in": "qty_in", "qty_scrap": "qty_scrap"})
    assert r.status_code == 201, r.text
    ds = r.json()["data"]["id"]
    values = query("SELECT line, sku, lot FROM quality_runs WHERE dataset_id=%s", (ds,))
    seen = {str(v).lower() for x in values for v in (x["line"], x["sku"], x["lot"]) if v is not None}
    assert "nan" not in seen, "a blank cell was stored as a line, product or lot called 'NaN'"
    assert {x["sku"] for x in values} == {"1001", None} and {x["lot"] for x in values} == {"451", None}
    assert {x["line"] for x in values} == {"1", "2", None}


def test_an_excel_sheet_keeps_text_codes_and_reads_date_cells(client, analyst_headers, test_tenant, on):
    from datetime import datetime

    import pandas as pd

    buf = io.BytesIO()
    pd.DataFrame({
        "fecha": [datetime(2026, 1, 1 + d % 28, 8) for d in range(30)],
        "producto": ["00123"] * 29 + [None],
        "lote": [451] * 28 + [None, 452],
        "entrada": [1000] * 30,
        "merma": [12.5] * 30,
        "temperatura": [180.5 + i for i in range(30)],
    }).to_excel(buf, index=False)
    r = client.post(f"{Q}/datasets", headers=analyst_headers,
                    files={"file": ("runs.xlsx", io.BytesIO(buf.getvalue()),
                                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
                    data={"name": "xlsx", "mapping": json.dumps(LATAM_MAPPING | {"line": None})})
    assert r.status_code == 201, r.text
    assert r.json()["data"]["rejected"] == {}
    rows = query("SELECT sku, lot FROM quality_runs WHERE dataset_id=%s", (r.json()["data"]["id"],))
    assert len(rows) == 30
    assert {x["sku"] for x in rows} == {"00123", None}, "a text cell '00123' was re-read as the number 123"
    assert {x["lot"] for x in rows} == {"451", "452", None}


def test_a_mapping_problem_names_its_reason_for_the_screen(client, analyst_headers, test_tenant, on):
    """The screen renders `errors.quality_mapping_invalid.<reason>`; without a
    reason it printed the raw field and problem codes ('lot: column_reused')."""
    r = upload(client, analyst_headers, make_csv(40), mapping={**MAPPING, "lot": "line"})
    assert r.status_code == 422
    assert r.json()["error_params"]["reason"] == "column_reused"
    assert count("quality_datasets", test_tenant["id"]) == 0


def test_an_upload_over_the_plan_file_ceiling_is_refused_and_stores_nothing(client, analyst_headers, test_tenant,
                                                                            monkeypatch, on):
    """Every other upload honours the tenant's per-file ceiling (25 MB free,
    5 MB trial); the module only checked the installation's, so a free company
    could push a file of any size through it."""
    from backend.config import settings
    from backend.db.connection import _json

    monkeypatch.setattr(settings, "testing_mode", False)
    execute("UPDATE tenants SET quota = %s WHERE id = %s", (_json({"max_dataset_size_mb": 1}), test_tenant["id"]))
    big = make_csv(40) + b"#" + b"a" * (2 * 1024 * 1024) + b"\n"
    for r in (upload(client, analyst_headers, big),
              client.post(f"{Q}/preview", headers=analyst_headers,
                          files={"file": ("r.csv", io.BytesIO(big), "text/csv")})):
        assert r.status_code == 403, r.text
        detail = r.json()["detail"]
        assert detail["code"] == "PLAN_LIMIT_REACHED" and detail["limit"] == "max_dataset_size_mb"
    assert count("quality_datasets", test_tenant["id"]) == 0 and count("quality_runs", test_tenant["id"]) == 0


def test_more_parameters_than_the_module_analyses_are_refused_not_cut(client, analyst_headers, test_tenant, on):
    """The import kept the first 40 parameters and dropped the rest without a
    word; the person had ticked them."""
    from backend.dataframes.quality import MAX_PARAMETERS

    n = MAX_PARAMETERS + 5
    header = "timestamp,qty_in,qty_scrap," + ",".join(f"p{i}" for i in range(n))
    rows = [f"2026-03-01T{h:02d}:00:00Z,100,{2 + h % 3}," + ",".join(str(h + i) for i in range(n)) for h in range(24)]
    r = upload(client, analyst_headers, ("\n".join([header, *rows]) + "\n").encode(),
               mapping={"timestamp": "timestamp", "qty_in": "qty_in", "qty_scrap": "qty_scrap",
                        "parameters": [f"p{i}" for i in range(n)]})
    assert r.status_code == 422, r.text
    e = r.json()
    assert e["error_code"] == "quality_mapping_invalid" and e["error_params"]["reason"] == "too_many_parameters"
    assert e["error_params"]["max"] == MAX_PARAMETERS
    assert count("quality_datasets", test_tenant["id"]) == 0


def test_every_mapping_reason_has_a_sentence_in_every_language():
    """Each reason `clean_mapping` (and the router's JSON check) can send must be
    a sentence of its own in es, en and pt — the generic one no longer prints codes."""
    import inspect
    import re
    from pathlib import Path

    from backend.modules.quality import api as router
    from backend.modules.quality import service

    src = inspect.getsource(service.clean_mapping) + inspect.getsource(router.import_file)
    reasons = set(re.findall(r'bad\([^,()]+, "(\w+)"', src)) | set(re.findall(r'"problem": "(\w+)"', src))
    assert reasons >= {"required", "unknown_column", "column_reused", "scrap_source_missing", "not_json"}
    ts = (Path(__file__).resolve().parents[2] / "Frontend" / "src" / "i18n" / "translations.ts").read_text(encoding="utf-8")
    blocks = re.split(r"\n  (?:es|en|pt): \{", ts)[1:]
    assert len(blocks) == 3
    for block in blocks:
        for reason in reasons:
            assert re.search(rf"""['"]errors\.quality_mapping_invalid\.{reason}['"]:""", block), reason
        generic = re.search(r"""['"]errors\.quality_mapping_invalid['"]:\s*(.+)""", block).group(1)
        assert "{field}" not in generic and "{problem}" not in generic, "the generic sentence prints raw codes"


def test_material_impact_lists_each_material_once_and_only_the_callers_warehouses(client, analyst_headers,
                                                                                   test_tenant, on):
    from uuid import uuid4

    from backend.auth.jwt_handler import create_access_token
    from backend.users import service as user_svc

    tid = test_tenant["id"]
    wh = {}
    for name in ("principal", "Norte"):
        wh[name] = query_one(
            """INSERT INTO warehouses (tenant_id, name) VALUES (%s, %s)
               ON CONFLICT (tenant_id, name) DO UPDATE SET name = EXCLUDED.name RETURNING id""", (tid, name))["id"]
    execute("INSERT INTO inventory_stock (tenant_id, sku, warehouse, current_stock, display_name) VALUES "
            "(%s,'RESIN','principal',500,'Resin'), (%s,'RESIN','Norte',70,'Resin')", (tid, tid))
    execute("INSERT INTO bom_items (tenant_id, parent_sku, child_sku, quantity) VALUES (%s,'WIDGET','RESIN',0.5)", (tid,))
    ds = upload(client, analyst_headers, make_csv()).json()["data"]["id"]
    assert client.post(f"{Q}/datasets/{ds}/analyze", headers=analyst_headers).status_code == 200

    d = client.get(f"{Q}/datasets/{ds}/material-impact", headers=analyst_headers).json()["data"]
    mats = d["items"][0]["materials"]
    assert len(mats) == 1, "a material kept in two warehouses was listed twice"
    assert mats[0]["current_stock"] == pytest.approx(570)

    email = f"norte-{uuid4().hex[:8]}@example.com"
    u = user_svc.create_user(tenant_id=tid, email=email, password="TestPass123!", role="analyst")
    user_svc.mark_verified(tid, u["id"])
    execute("UPDATE users SET warehouse_scope = %s::jsonb WHERE id = %s", (json.dumps([wh["Norte"]]), u["id"]))
    norte = {"Authorization": f"Bearer {create_access_token(u['id'], tid, 'analyst', email_verified=True)}"}
    d = client.get(f"{Q}/datasets/{ds}/material-impact", headers=norte).json()["data"]
    mats = d["items"][0]["materials"]
    assert len(mats) == 1 and mats[0]["current_stock"] == pytest.approx(70), \
        "a user limited to Norte was shown the stock of every warehouse"
