"""Re-sync cases: behaviour that changed in Python after the Rust groups were
first verified (2026-10-11), and was ported to the Rust twins afterwards.

    python tests/contract/run_section.py --section run_resync --python URL --rust URL \
        --env-file backend/.env --db postgresql://...

Each case sends the same request to both services and compares the status, the
error code, the normalized body and, where it matters, the row written. Two
changes cannot be exercised here because TESTING_MODE=true (required by the
harness) switches them off on BOTH sides: the suspended-tenant refusal of
admin-only writes and the per-tenant daily API-call ceiling. They are covered by
unit tests in backend-rs and listed as unverified in docs/rust-migration.md.
"""

from __future__ import annotations

import io
import json
import secrets
import zlib
import zipfile
from datetime import datetime, timezone


def run_resync(args, fx, db, h) -> list:
    API = h.API
    out: list = []
    cur = db.cursor()
    tag = secrets.token_hex(3)

    def record(name, route, method, path, problems):
        case = h.Case(name, method, path, route=route)
        hard = [p for p in problems if not p.startswith("(")]
        out.append((case, "FAIL" if hard else "PASS", problems))

    def both(name, route, method, path, *, who="admin", body=None, token=None, state=None, between=None):
        """Same request to both sides; `state()` is read after each, `between(side)`
        runs before each (reset what the other side must start from)."""
        resps, states = {}, {}
        for side, base in (("py", args.python), ("rs", args.rust)):
            if between:
                between(side)
            resps[side] = h.http(base, method, path, token=token or h.auth_for(fx, who), body=body)
            states[side] = state() if state else None
        rp, rr = resps["py"], resps["rs"]
        problems = []
        if rp.status != rr.status:
            problems.append(f"status python={rp.status} rust={rr.status}")
        problems += h.diff(h.normalize(rp.body, set()), h.normalize(rr.body, set()))
        if state:
            problems += [f"state {p}" for p in h.diff(states["py"], states["rs"])]
        if args.dump:
            print(f"\n--- {name}\nPY {rp.status} {json.dumps(rp.body)[:1200]}\nRS {rr.status} {json.dumps(rr.body)[:1200]}")
        record(name, route, method, path, problems)
        return rp, rr

    def new_session(label):
        r = h.http(args.python, "POST", f"{API}/sessions", token=h.auth_for(fx, "admin"),
                   body={"name": f"resync {label} {tag}"})
        if r.status not in (200, 201):
            raise SystemExit(f"creating a session failed: {r.status} {r.body}")
        return r.body["data"]["id"]

    # ── 10 entitlements: voice usage today, saved forecasts count RUNS ───────
    cur.execute("DELETE FROM voice_usage_daily WHERE tenant_id = %s", (fx.tenant_id,))
    cur.execute("""INSERT INTO voice_usage_daily (tenant_id, day, kind, amount)
                   VALUES (%s, (NOW() AT TIME ZONE 'UTC')::date, 'ai', 7),
                          (%s, (NOW() AT TIME ZONE 'UTC')::date, 'transcription', 123),
                          (%s, (NOW() AT TIME ZONE 'UTC')::date - 1, 'ai', 99)""",
                (fx.tenant_id,) * 3)
    both("resync entitlements: voice usage today", "GET /entitlements", "GET", f"{API}/entitlements")

    head, sibling, reforecast = new_session("head"), new_session("sibling"), new_session("reforecast")
    cur.execute("UPDATE sessions SET family_id = %s WHERE id IN (%s, %s)", (head, head, sibling))
    cur.execute("UPDATE sessions SET family_id = %s, is_reforecast = TRUE WHERE id = %s", (head, reforecast))
    cur.execute("""SELECT COUNT(DISTINCT CASE WHEN is_reforecast OR family_id IS NULL THEN id ELSE family_id END),
                          COUNT(*) FROM sessions WHERE tenant_id = %s AND archived_at IS NULL""", (fx.tenant_id,))
    runs, rows = cur.fetchone()
    rp, rr = both("resync entitlements: a family counts once", "GET /entitlements", "GET", f"{API}/entitlements")
    got = (rr.body or {}).get("data", {}).get("usage", {})
    problems = []
    if got.get("max_sessions") != runs:
        problems.append(f"usage.max_sessions is {got.get('max_sessions')} but the runs in the database are {runs} "
                        f"({rows} rows)")
    if got.get("voice_ai_calls_today") != 7 or got.get("voice_transcription_seconds_today") != 123:
        problems.append(f"voice usage today is {got.get('voice_ai_calls_today')}/"
                        f"{got.get('voice_transcription_seconds_today')}, expected 7/123 (yesterday's 99 must not count)")
    limits = (rr.body or {}).get("data", {}).get("limits", {})
    if "max_voice_ai_calls_per_day" not in limits:
        problems.append("limits carry no max_voice_ai_calls_per_day")
    record("resync entitlements: Rust numbers are the database's", "GET /entitlements", "GET",
           f"{API}/entitlements", problems)

    # ── an open session follows the account as it is now ─────────────────────
    analyst_tok = h.auth_for(fx, "analyst")
    try:
        cur.execute("UPDATE users SET role = 'viewer' WHERE id = %s", (fx.analyst_id,))
        both("resync auth: analyst demoted in the database (token still says analyst) cannot write",
             "POST /sessions", "POST", f"{API}/sessions", token=analyst_tok, body={"name": f"demoted {tag}"})
        both("resync auth: demoted account still reads", "GET /entitlements", "GET", f"{API}/entitlements",
             token=analyst_tok)
        cur.execute("UPDATE users SET role = 'analyst', status = 'inactive' WHERE id = %s", (fx.analyst_id,))
        rp, rr = both("resync auth: deactivated account is refused (401 account_not_active)",
                      "GET /entitlements", "GET", f"{API}/entitlements", token=analyst_tok)
        if rr.status != 401 or ((rr.body or {}).get("error_code") or (rr.body or {}).get("code")) != "account_not_active" \
                and "account_not_active" not in json.dumps(rr.body):
            record("resync auth: Rust says account_not_active", "GET /entitlements", "GET", f"{API}/entitlements",
                   [f"rust answered {rr.status} {json.dumps(rr.body)[:300]}"])
    finally:
        cur.execute("UPDATE users SET role = 'analyst', status = 'active' WHERE id = %s", (fx.analyst_id,))
    ghost = h.mint_access_token(fx.secret, "usr_ghost" + tag, fx.tenant_id, "admin")
    both("resync auth: a token of an account that does not exist", "GET /entitlements", "GET",
         f"{API}/entitlements", token=ghost)

    # ── 30 preferences: Portuguese is a language ─────────────────────────────
    def reset_prefs(side):
        cur.execute("DELETE FROM user_preferences WHERE user_id = %s", (fx.analyst_id,))
    both("resync preferences: pt accepted", "PATCH /me/preferences", "PATCH", f"{API}/me/preferences",
         who="analyst", body={"language": "pt"}, between=reset_prefs,
         state=lambda: _row(cur, "SELECT language, theme FROM user_preferences WHERE user_id = %s", (fx.analyst_id,)))
    both("resync preferences: fr refused with the new list", "PATCH /me/preferences", "PATCH",
         f"{API}/me/preferences", who="analyst", body={"language": "fr"})

    # ── 30 timezone: the training day in progress keeps its zone ─────────────
    def reset_tz(side):
        cur.execute("""UPDATE tenants SET settings = (COALESCE(settings, '{}'::jsonb) - 'training_day_hold')
                                                     || '{"timezone": "America/Costa_Rica"}'::jsonb
                        WHERE id = %s""", (fx.tenant_id,))
    both("resync timezone: moving the clock holds today's zone", "PATCH /tenant/timezone", "PATCH",
         f"{API}/tenant/timezone", body={"timezone": "America/Bogota"}, between=reset_tz,
         state=lambda: _row(cur, "SELECT settings->>'timezone', settings->'training_day_hold' "
                                 "FROM tenants WHERE id = %s", (fx.tenant_id,)))

    def reset_tz_held(side):
        reset_tz(side)
        cur.execute("""UPDATE tenants SET settings = settings || jsonb_build_object('training_day_hold',
                           jsonb_build_object('timezone', 'America/Mexico_City',
                                              'until', to_char(NOW() AT TIME ZONE 'UTC' + interval '3 hours',
                                                               'YYYY-MM-DD"T"HH24:MI:SS') || '+00:00'))
                        WHERE id = %s""", (fx.tenant_id,))
    both("resync timezone: a second hop does not end the first day sooner", "PATCH /tenant/timezone", "PATCH",
         f"{API}/tenant/timezone", body={"timezone": "America/Lima"}, between=reset_tz_held,
         state=lambda: _row(cur, "SELECT settings->>'timezone', settings->'training_day_hold'->>'timezone' "
                                 "FROM tenants WHERE id = %s", (fx.tenant_id,)))
    both("resync timezone: the usage count reads the held day", "GET /entitlements", "GET", f"{API}/entitlements")
    reset_tz("py")

    # ── 33 / 31 a back-test is never put on a schedule ───────────────────────
    bt = new_session("backtest")
    cur.execute("UPDATE sessions SET is_backtest = TRUE WHERE id = %s", (bt,))
    both("resync schedule: a back-test cannot be scheduled", "POST /sessions/{id}/schedule", "POST",
         f"{API}/sessions/{bt}/schedule", body={"cron_expr": "0 6 * * 1", "enabled": True},
         state=lambda: _row(cur, "SELECT COUNT(*) FROM scheduled_jobs WHERE session_id = %s", (bt,)))

    # ── 41 signal thresholds: a warehouse-scoped user cannot change the company's ─
    cur.execute("""INSERT INTO warehouses (tenant_id, name) VALUES (%s, %s)
                   ON CONFLICT (tenant_id, name) DO UPDATE SET name = EXCLUDED.name RETURNING id""",
                (fx.tenant_id, f"RS-{tag}"))
    wid = cur.fetchone()[0]
    r = h.http(args.python, "POST", f"{API}/users", token=h.auth_for(fx, "admin"), body={
        "email": f"contract-{tag}-rsscoped@stockai.demo", "role": "analyst", "full_name": "Resync scoped"})
    if r.status == 201:
        uid = r.body["data"]["user"]["id"]
        r2 = h.http(args.python, "PUT", f"{API}/users/{uid}/warehouse-scope", token=h.auth_for(fx, "admin"),
                    body={"warehouse_ids": [wid]})
        scoped = h.mint_access_token(fx.secret, uid, fx.tenant_id, "analyst")
        if r2.status == 200:
            both("resync thresholds: PUT by a scoped analyst is refused", "PUT /inventory/signal-thresholds",
                 "PUT", f"{API}/inventory/signal-thresholds", token=scoped,
                 body={"scope_type": "global", "order_now_factor": 1.1},
                 state=lambda: _row(cur, "SELECT COUNT(*) FROM stock_defaults WHERE tenant_id = %s", (fx.tenant_id,)))
            both("resync thresholds: DELETE by a scoped analyst is refused", "DELETE /inventory/signal-thresholds",
                 "DELETE", f"{API}/inventory/signal-thresholds", token=scoped)
            both("resync thresholds: PUT by an unscoped analyst still works", "PUT /inventory/signal-thresholds",
                 "PUT", f"{API}/inventory/signal-thresholds", who="analyst",
                 body={"scope_type": "global", "order_now_factor": 1.1})
            both("resync thresholds: invalid body by a scoped analyst is a 422, not a 403",
                 "PUT /inventory/signal-thresholds", "PUT", f"{API}/inventory/signal-thresholds", token=scoped,
                 body={"scope_type": "nonsense"})
            both("resync timezone: a scoped admin-level write is refused", "PATCH /tenant/timezone", "PATCH",
                 f"{API}/tenant/timezone", token=scoped, body={"timezone": "UTC"})
        else:
            record("resync thresholds setup", "-", "-", "-", [f"scoping failed: {r2.status} {r2.body}"])
    else:
        record("resync thresholds setup", "-", "-", "-", [f"creating the scoped analyst failed: {r.status}"])

    # ── 52 capabilities: the company's own AI provider ───────────────────────
    cur.execute("DELETE FROM tenant_ai_providers WHERE tenant_id = %s", (fx.tenant_id,))
    both("resync capabilities: no own provider", "GET /service-config/capabilities", "GET",
         f"{API}/service-config/capabilities", who="viewer")
    now = datetime.now(timezone.utc)
    for label, cols in (
            ("ready", dict(enabled=True, consecutive_failures=0, breaker_opened_at=None, last_failure_code=None)),
            ("failing", dict(enabled=True, consecutive_failures=2, breaker_opened_at=None,
                             last_failure_code="invalid_key")),
            ("paused", dict(enabled=True, consecutive_failures=5, breaker_opened_at=now,
                            last_failure_code="rate_limited")),
            ("cooled", dict(enabled=True, consecutive_failures=5,
                            breaker_opened_at=datetime(2020, 1, 1, tzinfo=timezone.utc),
                            last_failure_code="rate_limited")),
            ("switched off", dict(enabled=False, consecutive_failures=5, breaker_opened_at=now,
                                  last_failure_code="rate_limited"))):
        cur.execute("DELETE FROM tenant_ai_providers WHERE tenant_id = %s", (fx.tenant_id,))
        cur.execute("""INSERT INTO tenant_ai_providers (tenant_id, provider, model, enabled, consecutive_failures,
                                                        breaker_opened_at, last_failure_code)
                       VALUES (%s, 'openai', 'gpt-test', %s, %s, %s, %s)""",
                    (fx.tenant_id, cols["enabled"], cols["consecutive_failures"], cols["breaker_opened_at"],
                     cols["last_failure_code"]))
        rp, rr = both(f"resync capabilities: own provider {label}", "GET /service-config/capabilities", "GET",
                      f"{API}/service-config/capabilities", who="viewer")
        if label == "paused" and (rr.body or {}).get("data", {}).get("assistant") is not False:
            record("resync capabilities: a paused own provider turns the assistant off",
                   "GET /service-config/capabilities", "GET", f"{API}/service-config/capabilities",
                   [f"assistant is {(rr.body or {}).get('data', {}).get('assistant')!r}"])
    cur.execute("DELETE FROM tenant_ai_providers WHERE tenant_id = %s", (fx.tenant_id,))

    # ── 51 tenant export: forecasts leave as readable JSON ───────────────────
    sid = new_session("export")
    payload = {"sku_a": [{"ds": "2026-01-01", "yhat": 1.5}], "note": "contract"}
    cur.execute("""INSERT INTO session_results (session_id, tenant_id, forecasts, forecasts_z)
                   VALUES (%s, %s, '{"stale": true}'::jsonb, %s)
                   ON CONFLICT (session_id) DO UPDATE SET forecasts_z = EXCLUDED.forecasts_z,
                                                          forecasts = EXCLUDED.forecasts""",
                (sid, fx.tenant_id, zlib.compress(json.dumps(payload).encode())))
    files = {}
    for side, base in (("py", args.python), ("rs", args.rust)):
        r = h.http(base, "GET", f"{API}/tenant/export", token=h.auth_for(fx, "admin"))
        if r.status != 200:
            files[side] = None
            continue
        z = zipfile.ZipFile(io.BytesIO(r.raw))
        files[side] = {n: z.read(n) for n in z.namelist()}
    problems = []
    if files["py"] is None or files["rs"] is None:
        problems.append(f"export did not answer 200 on both sides (python={files['py'] is not None}, "
                        f"rust={files['rs'] is not None})")
    else:
        only_py = sorted(set(files["py"]) - set(files["rs"]))
        only_rs = sorted(set(files["rs"]) - set(files["py"]))
        if only_py or only_rs:
            problems.append(f"files only in python: {only_py[:8]}; only in rust: {only_rs[:8]}")
        for name in ("session_results.json", "voice_usage_daily.json", "oauth_grants.json",
                     "exchange_rates.json", "inventory_sync_profiles.json", "learning_attempts.json"):
            if name in files["py"] and name in files["rs"]:
                a, b = json.loads(files["py"][name]), json.loads(files["rs"][name])
                for p in h.diff(h.normalize(a, set()), h.normalize(b, set()))[:5]:
                    problems.append(f"{name}: {p}")
        try:
            sr = [r for r in json.loads(files["rs"]["session_results.json"]) if r["session_id"] == sid][0]
            if sr.get("forecasts") != payload or "forecasts_z" in sr:
                problems.append(f"rust session_results row is not the decoded forecasts: {str(sr)[:300]}")
        except Exception as e:  # noqa: BLE001
            problems.append(f"rust session_results.json unreadable: {e}")
    record("resync export: forecasts decoded, new tables present", "GET /tenant/export", "GET",
           f"{API}/tenant/export", problems)

    return out


def _row(cur, sql, params):
    cur.execute(sql, params)
    r = cur.fetchone()
    return [None if v is None else (v if isinstance(v, (str, int, float, bool, dict, list)) else str(v)) for v in r]
