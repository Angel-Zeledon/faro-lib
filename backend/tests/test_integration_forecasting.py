"""
PHASE 2 — End-to-end integration: full wizard → mock training → results.
Uses mock.patch to replace forecasting_core.engine.ForecastEngine with a stub
that completes instantly with deterministic results.
Tests that the runner stores results correctly and endpoints serve them.
"""

import pytest
from unittest import mock
from datetime import date, timedelta


def _make_mock_engine(n_skus: int = 3, horizon: int = 14):
    """
    Returns a MagicMock that mimics ForecastEngine's interface.
    Produces deterministic synthetic outputs.
    """
    import random
    rng = random.Random(42)
    skus = [f"SKU_{i + 1:03d}" for i in range(n_skus)]
    hist_start = date(2023, 1, 1)
    fc_start = date(2023, 4, 1)

    # Minimal historical DataFrame stub
    mock_df = mock.MagicMock()
    mock_df.empty = False
    mock_df.__bool__ = lambda self: True

    # Forecast rows in the shape `Pipeline` writes into forecast_df today:
    # lower/upper plus one q-key per configured quantile, built with the
    # engine's own band helper and default quantiles. These used to be
    # `p90_lo`/`p90_hi`, which the engine no longer emits, so every test here
    # walked runner.py's legacy fallback instead of the path real sessions take.
    from forecasting_core.config.config import ForecastConfig
    from forecasting_core.inference.predictor import _compute_quantile_bounds
    quantiles = ForecastConfig().quantiles
    fc_rows = []
    for sku in skus:
        for step in range(horizon):
            value = round(rng.uniform(10, 100), 2)
            row = {
                "sku": sku,
                "store": None,
                "model": "lightgbm",
                "step": step + 1,
                "date": (fc_start + timedelta(days=step)).isoformat(),
                "forecast": value,
            }
            row.update(_compute_quantile_bounds(value, round(rng.uniform(1, 8), 2), quantiles))
            fc_rows.append(row)

    metrics_rows = [
        {"sku": sku, "model": "lightgbm", "mae": 3.5, "rmse": 5.1, "wape": 0.12}
        for sku in skus
    ]
    # `get_inventory_report()` returns {"recommendations": [...]} with the
    # columns of InventoryAdvisor.summary_df — the engine is never given a stock
    # level, so risk/coverage are None and the action is UNKNOWN. (This stub
    # used to return {"rows": [...]}, a key no reader looks for.)
    inventory_rows = [
        {"sku": sku, "action": "UNKNOWN", "stockout_risk": None,
         "reorder_point": 100.0, "safety_stock": 20.0, "days_coverage": None,
         "forecast_mean": 50.0, "overstock_alert": False}
        for sku in skus
    ]

    engine = mock.MagicMock()
    engine._df = mock_df
    engine._run_id = "mock_run_001"
    engine.get_forecast.return_value = {"rows": fc_rows, "n_skus": n_skus, "horizon": horizon}
    engine.get_metrics.return_value = {
        "rows": metrics_rows, "n_models": 1, "n_skus": n_skus,
        "by_model": {"lightgbm": {
            "avg_mae": 3.5, "avg_rmse": 5.1, "avg_wape": 0.12,
            "avg_bias": 0.01, "avg_mape": 0.15, "avg_smape": 0.14,
        }},
    }
    engine.get_inventory_report.return_value = {"recommendations": inventory_rows}
    engine.generate_report.return_value = {}
    engine.get_routing_plan.return_value = {"rows": [{"sku": s, "assigned_model": "lightgbm"} for s in skus]}
    engine.get_data_quality_report.return_value = {
        "n_series": n_skus, "issues": [],
        "rows": [{"sku": s, "completeness": 1.0, "n_rows": 90} for s in skus],
    }
    # Everything the runner puts into the stored training result has to be
    # JSON-serialisable. A MagicMock's auto-attributes are not, so any engine
    # method the runner persists must be stubbed here explicitly — otherwise the
    # failure surfaces as "MagicMock is not JSON serializable" from psycopg2,
    # far away from the method that was actually missing.
    engine.get_demand_risk.return_value = {}
    engine.get_policy_backtest.return_value = {}
    engine.get_run_warnings.return_value = {"validation": [], "corrections": []}
    engine.export_config.return_value = None
    return engine


@pytest.mark.integration
class TestMockedTrainingE2E:
    """
    Full E2E: configure session → trigger training → worker calls runner
    → mock engine completes → results available via API.
    """

    def _run_training_synchronously(self, tenant_id: str, session_id: str, mock_engine):
        """
        Simulates what the worker does: calls run_training_job synchronously
        with the engine mocked out.
        ForecastEngine is imported inside run_training_job, so we patch the
        source module (forecasting_core.engine.ForecastEngine).
        """
        from backend.workers.runner import run_training_job
        from backend.training.job_service import list_jobs_for_session
        jobs = list_jobs_for_session(tenant_id, session_id)
        assert jobs, "No jobs created for session"
        job_id = jobs[0]["id"]

        with mock.patch("forecasting_core.engine.ForecastEngine") as MockFE:
            MockFE.from_dict.return_value = mock_engine
            run_training_job(tenant_id, session_id, job_id)

        return job_id

    def test_e2e_training_completes_and_stores_results(
        self, client, auth_headers, configured_session, registered_user
    ):
        tid = registered_user["tenant"]["id"]
        sid = configured_session["id"]
        mock_engine = _make_mock_engine(n_skus=2)

        # Trigger training
        train_resp = client.post(f"/api/v1/sessions/{sid}/train", headers=auth_headers)
        assert train_resp.status_code == 202

        # Simulate worker
        self._run_training_synchronously(tid, sid, mock_engine)

        # Assert results available
        results_resp = client.get(f"/api/v1/sessions/{sid}/results", headers=auth_headers)
        assert results_resp.status_code == 200
        data = results_resp.json()["data"]
        assert "metrics" in data
        assert data["metrics"]["n_skus"] == 2

    def test_e2e_forecast_series_available_after_training(
        self, client, auth_headers, configured_session, registered_user
    ):
        tid = registered_user["tenant"]["id"]
        sid = configured_session["id"]
        mock_engine = _make_mock_engine(n_skus=2)

        client.post(f"/api/v1/sessions/{sid}/train", headers=auth_headers)
        self._run_training_synchronously(tid, sid, mock_engine)

        resp = client.get(f"/api/v1/sessions/{sid}/forecast-series/SKU_001", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert len(data["forecast"]) == 14
        assert data["model"] == "lightgbm"

    def test_e2e_stored_forecast_keeps_the_engine_band(
        self, client, auth_headers, configured_session, registered_user
    ):
        """What the runner persists from an engine-shaped forecast: lower/upper
        exactly as the engine emitted them and every q-key, read back from the
        DB. A regression in runner.py's q-key handling fails here; with the old
        p90_lo/p90_hi fixture it could not."""
        from backend.db import session_store
        from backend.inventory.service import _point_sigma, _Q90_Z

        tid = registered_user["tenant"]["id"]
        sid = configured_session["id"]
        mock_engine = _make_mock_engine(n_skus=2)
        emitted = mock_engine.get_forecast.return_value["rows"]

        client.post(f"/api/v1/sessions/{sid}/train", headers=auth_headers)
        self._run_training_synchronously(tid, sid, mock_engine)

        stored = session_store.get_forecasts(tid, sid)
        pts = stored["SKU_001"]["lightgbm"]["forecast"]
        src = [r for r in emitted if r["sku"] == "SKU_001"]
        assert len(pts) == len(src) == 14
        for pt, r in zip(pts, src):
            assert pt["lower"] == r["lower"] and pt["upper"] == r["upper"]
            for q in ("q5", "q10", "q25", "q50", "q75", "q90", "q95"):
                assert pt[q] == r[q]
            assert _point_sigma(pt) == (r["q90"] - r["forecast"]) / _Q90_Z

        # The training-time recommendations land where readers look for them.
        result = session_store.get_training_result(tid, sid)
        recs = result["inventory"]["recommendations"]
        assert {r["sku"] for r in recs} == {"SKU_001", "SKU_002"}

    def test_e2e_session_status_is_completed_after_training(
        self, client, auth_headers, configured_session, registered_user
    ):
        tid = registered_user["tenant"]["id"]
        sid = configured_session["id"]
        mock_engine = _make_mock_engine(n_skus=2)

        client.post(f"/api/v1/sessions/{sid}/train", headers=auth_headers)
        self._run_training_synchronously(tid, sid, mock_engine)

        resp = client.get(f"/api/v1/sessions/{sid}", headers=auth_headers)
        assert resp.json()["data"]["status"] == "COMPLETED"

    def test_e2e_job_status_is_completed_after_training(
        self, client, auth_headers, configured_session, registered_user
    ):
        tid = registered_user["tenant"]["id"]
        sid = configured_session["id"]
        mock_engine = _make_mock_engine(n_skus=2)

        train_resp = client.post(f"/api/v1/sessions/{sid}/train", headers=auth_headers)
        job_id = train_resp.json()["data"]["job_id"]
        self._run_training_synchronously(tid, sid, mock_engine)

        job_resp = client.get(f"/api/v1/jobs/{job_id}", headers=auth_headers)
        assert job_resp.json()["data"]["status"] == "COMPLETED"

    def test_e2e_metrics_have_correct_sku_count(
        self, client, auth_headers, configured_session, registered_user
    ):
        tid = registered_user["tenant"]["id"]
        sid = configured_session["id"]
        mock_engine = _make_mock_engine(n_skus=3)

        client.post(f"/api/v1/sessions/{sid}/train", headers=auth_headers)
        self._run_training_synchronously(tid, sid, mock_engine)

        resp = client.get(f"/api/v1/sessions/{sid}/metrics", headers=auth_headers)
        rows = resp.json()["data"]["rows"]
        skus_in_metrics = {r["sku"] for r in rows}
        assert len(skus_in_metrics) == 3

    def test_e2e_training_records_model_metrics_history(
        self, client, auth_headers, configured_session, registered_user
    ):
        """docs/stability.md 6.b: a training run's per-model accuracy must
        land in training_run_metrics, not only in the session's own JSONB —
        that table is the only place accuracy can be compared across runs."""
        from backend.db.connection import query_one

        tid = registered_user["tenant"]["id"]
        sid = configured_session["id"]
        mock_engine = _make_mock_engine(n_skus=2)

        client.post(f"/api/v1/sessions/{sid}/train", headers=auth_headers)
        self._run_training_synchronously(tid, sid, mock_engine)

        row = query_one(
            "SELECT * FROM training_run_metrics WHERE tenant_id = %s AND session_id = %s AND model = %s",
            (tid, sid, "lightgbm"),
        )
        assert row is not None
        assert row["avg_mae"] == 3.5
        assert row["avg_wape"] == 0.12

    def test_retraining_the_same_session_overwrites_its_metrics_row(
        self, client, auth_headers, configured_session, registered_user
    ):
        """UNIQUE (session_id, model) must upsert, not duplicate or reject."""
        from backend.db.connection import query

        tid = registered_user["tenant"]["id"]
        sid = configured_session["id"]

        client.post(f"/api/v1/sessions/{sid}/train", headers=auth_headers)
        self._run_training_synchronously(tid, sid, _make_mock_engine(n_skus=2))

        client.post(f"/api/v1/sessions/{sid}/train", headers=auth_headers)
        self._run_training_synchronously(tid, sid, _make_mock_engine(n_skus=2))

        rows = query(
            "SELECT * FROM training_run_metrics WHERE tenant_id = %s AND session_id = %s AND model = %s",
            (tid, sid, "lightgbm"),
        )
        assert len(rows) == 1


@pytest.mark.integration
class TestRunnerConfigBuilder:
    def test_build_engine_config_with_full_wizard(self, configured_session, registered_user):
        from backend.workers.runner import build_engine_config
        tid = registered_user["tenant"]["id"]
        sid = configured_session["id"]
        config = build_engine_config(tid, sid)

        assert config["columns"]["date"] == "date"
        assert config["columns"]["target"] == "sales"
        # Phase 1 migrated the single `group` key to a `group_keys` list.
        assert config["columns"]["group_keys"] == ["sku"]

    def test_build_engine_config_missing_dataset_returns_empty_path(self, test_session, registered_user):
        from backend.workers.runner import build_engine_config
        tid = registered_user["tenant"]["id"]
        sid = test_session["id"]
        config = build_engine_config(tid, sid)
        assert config["data"]["path"] == ""

    def test_build_engine_config_includes_model_dict(self, configured_session, registered_user):
        from backend.workers.runner import build_engine_config
        tid = registered_user["tenant"]["id"]
        sid = configured_session["id"]
        config = build_engine_config(tid, sid)
        assert "lightgbm" in config["models"]
