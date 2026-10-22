"""The sync health view: what is flowing, what is late, and what needs a person.

A company with a database sync, a nightly stock file and an ERP pushing deltas
has three kinds of source and, until now, three places to look. This answers one
question — "is my stock current, and is anything waiting for me?" — from what is
already recorded: the profiles and their runs (`inventory_sync_profiles`,
`inventory_sync_runs`), the file-drop sources and their held files, and the
freshness the scheduler already computes. It writes nothing.

`attention` is the heart of it: each item is something only a person can settle,
with a code the screen renders and the ids it needs to offer the action:

    held_file       a stock file waits for a decision (first file, renamed
                    column, braked...)  -> confirm it or reject it
    sync_blocked    the safety brake paused a sync, or its source is blocked
    source_error    the SFTP/S3 source cannot be reached or refused us
    stale           no data within twice the expected cadence
    rows_rejected   the last run applied but refused some rows (a mapping gap)
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from backend.db.connection import query

# Worst first: a person reads the list top-down.
SEVERITY_ORDER = {"critical": 0, "action": 1, "warning": 2, "info": 3}
RECENT_DAYS = 7


def _iso(value: Any) -> Any:
    return value.isoformat() if hasattr(value, "isoformat") else value


def _last_runs(tenant_id: str) -> dict[str, dict]:
    rows = query(
        """SELECT DISTINCT ON (profile_id) profile_id, id, status, trigger_kind, started_at, finished_at,
                  rows_read, rows_valid, created, updated, unchanged, rejected, error_code,
                  rejected_sample, brake_overridden
             FROM inventory_sync_runs WHERE tenant_id = %s ORDER BY profile_id, started_at DESC""",
        (tenant_id,))
    return {r["profile_id"]: r for r in rows}


def _run_public(run: Optional[dict]) -> Optional[dict]:
    if not run:
        return None
    return {"id": run["id"], "status": run["status"], "at": _iso(run.get("finished_at") or run["started_at"]),
            "rows_read": run["rows_read"], "created": run["created"], "updated": run["updated"],
            "unchanged": run["unchanged"], "rejected": run["rejected"], "error_code": run.get("error_code"),
            "brake_overridden": bool(run.get("brake_overridden"))}


def _file_counts(tenant_id: str) -> dict[str, dict[str, int]]:
    rows = query(
        """SELECT f.source_id, f.status, COUNT(*) AS n FROM file_drop_files f
             JOIN file_drop_sources s ON s.id = f.source_id
            WHERE f.tenant_id = %s AND s.target_kind = 'stock'
              AND f.seen_at > NOW() - make_interval(days => %s) GROUP BY f.source_id, f.status""",
        (tenant_id, RECENT_DAYS))
    out: dict[str, dict[str, int]] = {}
    for r in rows:
        out.setdefault(r["source_id"], {})[r["status"]] = int(r["n"])
    return out


def overview(tenant_id: str) -> dict:
    from backend.inventory_sync import scheduler

    profiles_ = query("SELECT * FROM inventory_sync_profiles WHERE tenant_id = %s ORDER BY created_at", (tenant_id,))
    stock_sources = query("SELECT * FROM file_drop_sources WHERE tenant_id = %s AND target_kind = 'stock' "
                          "ORDER BY created_at", (tenant_id,))
    if not profiles_ and not stock_sources:
        return {"state": "none", "attention": [], "sources": [], "data_as_of": None}

    fresh = {p["profile_id"]: p for p in scheduler.freshness(tenant_id)["profiles"]}
    runs = _last_runs(tenant_id)
    counts = _file_counts(tenant_id)
    by_profile_source = {s["sync_profile_id"]: s for s in stock_sources if s.get("sync_profile_id")}
    held = query(
        """SELECT f.id, f.source_id, f.remote_name, f.reason_code, f.reason_params, f.seen_at,
                  s.name AS source_name
             FROM file_drop_files f JOIN file_drop_sources s ON s.id = f.source_id
            WHERE f.tenant_id = %s AND s.target_kind = 'stock' AND f.status = 'held'
            ORDER BY f.seen_at DESC LIMIT 50""", (tenant_id,))

    attention: list[dict] = []
    for h in held:
        # The sentence's params only: the stored analysis of a first file is the
        # file screen's business and can be large.
        params = {k: v for k, v in (h.get("reason_params") or {}).items()
                  if isinstance(v, (str, int, float, bool))}
        attention.append({"kind": "held_file", "severity": "action", "code": h["reason_code"], "params": params,
                          "source_id": h["source_id"], "source_name": h["source_name"],
                          "file_id": h["id"], "file_name": h["remote_name"], "at": _iso(h["seen_at"])})

    sources: list[dict] = []
    for p in profiles_:
        origin_src = by_profile_source.get(p["id"])
        origin = "database" if p.get("data_source_id") else ("file_drop" if origin_src else "push")
        f = fresh.get(p["id"], {})
        state = f.get("state") or "stale"
        run = runs.get(p["id"])
        sources.append({
            "id": p["id"], "name": p["name"], "origin": origin,
            "origin_name": (origin_src or {}).get("name"), "source_id": (origin_src or {}).get("id"),
            "state": state, "health": p.get("health"), "enabled": bool(p.get("enabled")),
            "data_as_of": f.get("data_as_of"), "running": bool(f.get("running")),
            "expected_minutes": int(p.get("interval_minutes") or 0) or None,
            "last_run": _run_public(run),
            "files_7d": counts.get(origin_src["id"], {}) if origin_src else None,
        })
        if p.get("health") in ("paused", "blocked"):
            attention.append({"kind": "sync_blocked", "severity": "critical", "profile_id": p["id"], "name": p["name"],
                              "code": p.get("health_reason") or "inventory_sync_blocked",
                              "origin": origin, "source_id": (origin_src or {}).get("id")})
        elif state == "stale" and p.get("enabled"):
            attention.append({"kind": "stale", "severity": "warning", "profile_id": p["id"], "name": p["name"],
                              "data_as_of": f.get("data_as_of"), "origin": origin,
                              "source_id": (origin_src or {}).get("id")})
        if run and run["status"] == "success" and int(run.get("rejected") or 0) > 0:
            codes = sorted({s.get("code") for s in (run.get("rejected_sample") or []) if s.get("code")})[:5]
            attention.append({"kind": "rows_rejected", "severity": "info", "profile_id": p["id"], "name": p["name"],
                              "count": int(run["rejected"]), "codes": codes, "run_id": run["id"],
                              "at": _iso(run.get("finished_at"))})

    for s in stock_sources:
        if s.get("sync_profile_id") in {p["id"] for p in profiles_}:
            if s["status"] in ("error", "blocked"):
                attention.append({"kind": "source_error", "severity": "critical" if s["status"] == "blocked" else "warning",
                                  "source_id": s["id"], "name": s["name"], "code": s.get("last_error_code"),
                                  "at": _iso(s.get("last_checked_at"))})
            continue
        # A stock source that has not produced a profile yet: waiting for its
        # first file, or for a person to confirm what that file means.
        waiting = any(h["source_id"] == s["id"] for h in held)
        sources.append({
            "id": s["id"], "name": s["name"], "origin": "file_drop", "origin_name": s["name"], "source_id": s["id"],
            "state": "needs_confirmation" if waiting else "waiting_first_file", "health": None,
            "enabled": bool(s.get("enabled")), "data_as_of": None, "running": False,
            "expected_minutes": s.get("expected_minutes"), "last_run": None, "files_7d": counts.get(s["id"], {}),
        })
        if s["status"] in ("error", "blocked"):
            attention.append({"kind": "source_error", "severity": "critical" if s["status"] == "blocked" else "warning",
                              "source_id": s["id"], "name": s["name"], "code": s.get("last_error_code"),
                              "at": _iso(s.get("last_checked_at"))})

    attention.sort(key=lambda a: (SEVERITY_ORDER.get(a["severity"], 9), str(a.get("at") or "")))
    if any(a["severity"] == "critical" for a in attention):
        state = "blocked"
    elif attention and any(a["severity"] in ("action", "warning") for a in attention):
        state = "attention"
    else:
        known = [s["data_as_of"] for s in sources if s["data_as_of"]]
        state = "fresh" if known else "waiting"
    as_of = min((s["data_as_of"] for s in sources if s["data_as_of"]), default=None)
    return {"state": state, "attention": attention, "sources": sources, "data_as_of": as_of,
            "generated_at": datetime.now(timezone.utc).isoformat()}
