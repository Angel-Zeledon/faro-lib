"""Cost centers, approval chains and an order's cost-center attribution: the
management half (the decision path is `po_chain_service.py`, the pure rules are
`cost_center_chain_core.py`).

Centers and chains are NEVER deleted (an order, a budget and an approval keep
pointing at them): they are deactivated. Writes to either are company-wide
settings, so the routes refuse a user limited to some warehouses.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

import psycopg2
import psycopg2.errors
import psycopg2.extras

from backend.db.connection import query, query_one, transaction
from backend.errors import AppError
from backend.inventory import cost_center_chain_core as core
from backend.inventory import po_chain_service as chains_svc

log = logging.getLogger(__name__)

MAX_NAME_LENGTH = 120
MAX_CODE_LENGTH = 40
MAX_AMOUNT = 1e12
MAX_SPAN_DAYS = 3660
PERSON = "COALESCE(NULLIF(full_name, ''), split_part(email, '@', 1))"


def center_not_found() -> AppError:
    return AppError("cost_center_not_found", "Cost center not found", status_code=404)


def chain_not_found() -> AppError:
    return AppError("approval_chain_not_found", "Approval chain not found", status_code=404)


def _inactive() -> AppError:
    return AppError("cost_center_inactive", "That cost center is not active", status_code=409)


def _lock(conn, tenant_id: str, what: str) -> None:
    query("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"{what}:{tenant_id}",), conn=conn)


def _strip(value: Optional[str]) -> str:
    return (value or "").strip()


# ── Cost centers ─────────────────────────────────────────────────────────────

_CENTER_COLS = "id, code, name, parent_id, active, created_at, updated_at"


def _center_json(r: dict) -> dict:
    return {"id": r["id"], "code": r["code"], "name": r["name"], "parent_id": r["parent_id"],
            "active": r["active"], "created_at": r["created_at"], "updated_at": r["updated_at"]}


def list_centers(tenant_id: str) -> dict:
    rows = query(f"SELECT {_CENTER_COLS} FROM cost_centers WHERE tenant_id = %s "
                 "ORDER BY lower(code), id", (tenant_id,))
    chain_of = {r["cost_center_id"]: r["id"] for r in query(
        "SELECT id, cost_center_id FROM approval_chains WHERE tenant_id = %s AND active",
        (tenant_id,)) if r["cost_center_id"]}
    by_id = {r["id"]: r for r in rows}
    order: list[tuple[dict, int, str]] = []
    seen: set[str] = set()

    # Depth-first so a child follows its parent; a cycle or a dangling parent
    # (the evaluator fails closed on those) is listed as a root, never dropped.
    def walk(node: dict, depth: int, path: str) -> None:
        if node["id"] in seen or depth > core.MAX_DEPTH:
            return
        seen.add(node["id"])
        here = node["code"] if not path else f"{path} / {node['code']}"
        order.append((node, depth, here))
        for kid in rows:
            if kid["parent_id"] == node["id"]:
                walk(kid, depth + 1, here)

    for r in rows:
        if r["parent_id"] is None or r["parent_id"] not in by_id:
            walk(r, 0, "")
    for r in rows:                                   # whatever a cycle left out
        if r["id"] not in seen:
            walk(r, 0, "")
    items = []
    for r, depth, path in order:
        d = _center_json(r)
        d["depth"] = depth
        d["path"] = path
        d["chain_id"] = chain_of.get(r["id"])
        items.append(d)
    return {"items": items}


def _parent_problem(problem: str) -> AppError:
    if problem == "cycle":
        return AppError("cost_center_parent_invalid",
                        "A cost center cannot sit under itself or one of its own children",
                        status_code=409, params={"problem": "cycle", "max_depth": core.MAX_DEPTH})
    return AppError("cost_center_parent_invalid", "The cost center tree would be too deep",
                    status_code=409, params={"problem": "too_deep", "max_depth": core.MAX_DEPTH})


def reparent_problem(centers: list[dict], center_id: str, parent: str) -> Optional[str]:
    """Would putting `center_id` under `parent` make a cycle, or a tree deeper
    than `MAX_DEPTH`? (Management-side guard; the evaluator also survives a
    cycle that got into the table some other way.)"""
    if parent == center_id or parent in core.descendants(centers, center_id):
        return "cycle"
    by_id = {c["id"]: c for c in centers}
    depth_above = 0
    cur: Optional[str] = parent
    while cur:
        depth_above += 1
        if depth_above > core.MAX_DEPTH:
            return "too_deep"
        node = by_id.get(cur)
        cur = (node.get("parent_id") or None) if node else None
    deepest_below = 0
    level = [center_id]
    guard = 0
    while level and guard <= core.MAX_DEPTH + 1:
        nxt = [c["id"] for c in centers if c.get("parent_id") in level]
        if nxt:
            deepest_below += 1
        level = nxt
        guard += 1
    if depth_above + deepest_below > core.MAX_DEPTH:
        return "too_deep"
    return None


def _clean_text(value: Optional[str], field: str) -> str:
    s = _strip(value)
    if not s:
        raise AppError("cost_center_invalid", f"{field} cannot be blank", status_code=422,
                       params={"field": field})
    return s


def create_center(tenant_id: str, user_id: str, code: str, name: str,
                  parent_id: Optional[str], active: Optional[bool]) -> dict:
    code = _clean_text(code, "code")
    name = _clean_text(name, "name")
    parent = _strip(parent_id) or None
    with transaction() as conn:
        _lock(conn, tenant_id, "cost_centers")
        if parent:
            centers = chains_svc.load_centers(tenant_id)
            p = next((c for c in centers if c["id"] == parent), None)
            if p is None:
                raise center_not_found()
            if not p["active"]:
                raise _inactive()
            problem = reparent_problem(centers + [{"id": "\x00new", "parent_id": parent, "active": True}],
                                       "\x00new", parent)
            if problem:
                raise _parent_problem(problem)
        try:
            row = query_one(
                """INSERT INTO cost_centers (tenant_id, code, name, parent_id, active, created_by)
                   VALUES (%s, %s, %s, %s, COALESCE(%s, TRUE), %s)
                RETURNING """ + _CENTER_COLS,
                (tenant_id, code, name, parent, active, user_id), conn=conn)
        except psycopg2.errors.UniqueViolation:
            raise AppError("cost_center_code_taken", "Another cost center already uses that code",
                           status_code=409, params={"code": code}) from None
    log.info("[cost-center] CREATED tenant=%s id=%s by=%s", tenant_id, row["id"], user_id)
    return row


def update_center(tenant_id: str, user_id: str, center_id: str, fields: dict) -> dict:
    """`fields` holds only what the caller sent: code, name, parent_id, active."""
    with transaction() as conn:
        _lock(conn, tenant_id, "cost_centers")
        current = query_one(
            f"SELECT {_CENTER_COLS} FROM cost_centers WHERE id = %s AND tenant_id = %s FOR UPDATE",
            (center_id, tenant_id), conn=conn)
        if current is None:
            raise center_not_found()
        code = _clean_text(fields["code"], "code") if "code" in fields else current["code"]
        name = _clean_text(fields["name"], "name") if "name" in fields else current["name"]
        active = fields["active"] if fields.get("active") is not None else current["active"]
        if "parent_id" in fields:
            parent = _strip(fields["parent_id"]) or None
        else:
            parent = current["parent_id"]
        if parent != current["parent_id"] and parent:
            centers = chains_svc.load_centers(tenant_id)
            p = next((c for c in centers if c["id"] == parent), None)
            if p is None:
                raise center_not_found()
            if not p["active"]:
                raise _inactive()
            problem = reparent_problem(centers, center_id, parent)
            if problem:
                raise _parent_problem(problem)
        if (code == current["code"] and name == current["name"] and active == current["active"]
                and parent == current["parent_id"]):
            return {**_center_json(current), "changed": False}
        try:
            row = query_one(
                """UPDATE cost_centers SET code = %s, name = %s, parent_id = %s, active = %s,
                          updated_at = NOW()
                    WHERE id = %s AND tenant_id = %s RETURNING """ + _CENTER_COLS,
                (code, name, parent, active, center_id, tenant_id), conn=conn)
        except psycopg2.errors.UniqueViolation:
            raise AppError("cost_center_code_taken", "Another cost center already uses that code",
                           status_code=409, params={"code": code}) from None
    log.info("[cost-center] UPDATED tenant=%s id=%s by=%s", tenant_id, center_id, user_id)
    return {**_center_json(row), "changed": True}


# ── Spend per center ─────────────────────────────────────────────────────────

def _parse_day(raw: str, field: str) -> date:
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        raise AppError("date_invalid_iso", f"{field} must be an ISO date (YYYY-MM-DD)",
                       status_code=422, params={"field": field}) from None


def month_bounds(today: date) -> tuple[date, date]:
    first = today.replace(day=1)
    nxt = date(first.year + 1, 1, 1) if first.month == 12 else date(first.year, first.month + 1, 1)
    return first, nxt - timedelta(days=1)


def roll_up(centers: list[dict], own: dict[str, float]) -> dict[str, float]:
    """Adds each center's own ordered value to every ancestor (cycle-safe)."""
    return {c["id"]: sum(own.get(d, 0.0) for d in core.descendants(centers, c["id"]))
            for c in centers}


def spend(tenant_id: str, raw_from: Optional[str], raw_to: Optional[str]) -> dict:
    today = datetime.now(timezone.utc).date()
    start, end = month_bounds(today)
    if raw_from is not None:
        start = _parse_day(raw_from, "from")
    if raw_to is not None:
        end = _parse_day(raw_to, "to")
    if end < start or (end - start).days + 1 > MAX_SPAN_DAYS:
        raise AppError("cost_center_period_invalid",
                       "The period is backwards or longer than ten years",
                       status_code=422, params={"field": "to"})
    centers = chains_svc.load_centers(tenant_id)
    known = {c["id"] for c in centers}
    # Ordered (approved / modified) lines of non-cancelled orders generated in
    # the period, per attributed center. A line with no cost is COUNTED, never
    # priced at zero.
    rows = query(
        """SELECT l.cost_center_id,
                  COALESCE(SUM(i.final_qty * i.unit_cost) FILTER (WHERE i.unit_cost IS NOT NULL), 0)::float8 AS ordered,
                  COUNT(*) FILTER (WHERE i.unit_cost IS NULL) AS unknown,
                  COUNT(DISTINCT l.id) AS orders
             FROM inventory_po_log l
             JOIN inventory_po_items i ON i.po_log_id = l.id
            WHERE l.tenant_id = %s AND l.cancelled_at IS NULL
              AND l.generated_at >= %s::date AND l.generated_at < (%s::date + 1)
              AND i.status IN ('approved', 'modified')
            GROUP BY l.cost_center_id""", (tenant_id, start, end))
    own: dict[str, float] = {}
    unknown: dict[str, int] = {}
    orders: dict[str, int] = {}
    unattributed = {"ordered": 0.0, "unknown_cost_lines": 0, "orders": 0}
    for r in rows:
        c = r["cost_center_id"]
        if c is not None and c in known:
            own[c] = float(r["ordered"])
            unknown[c] = int(r["unknown"])
            orders[c] = int(r["orders"])
        else:
            # No center, or one that no longer exists: shown apart, never dropped.
            unattributed["ordered"] += float(r["ordered"])
            unattributed["unknown_cost_lines"] += int(r["unknown"])
            unattributed["orders"] += int(r["orders"])
    rolled = roll_up(centers, own)
    budgets = query(
        """SELECT root_id, scope_value, amount, currency, hard_cap, period_start, period_end
             FROM purchase_budgets
            WHERE tenant_id = %s AND scope_type = 'cost_center' AND active AND superseded_by IS NULL
              AND period_start <= %s::date AND period_end >= %s::date""", (tenant_id, end, start))
    names = query("SELECT id, code, name, parent_id, active FROM cost_centers WHERE tenant_id = %s "
                  "ORDER BY lower(code), id", (tenant_id,))
    items = []
    for n in names:
        items.append({
            "id": n["id"], "code": n["code"], "name": n["name"], "parent_id": n["parent_id"],
            "active": n["active"],
            "own_ordered": own.get(n["id"], 0.0),
            "rolled_up_ordered": rolled.get(n["id"], 0.0),
            "unknown_cost_lines": unknown.get(n["id"], 0),
            "orders": orders.get(n["id"], 0),
            "budgets": [{"root_id": b["root_id"], "amount": b["amount"], "currency": b["currency"],
                         "hard_cap": b["hard_cap"], "period_start": b["period_start"].isoformat(),
                         "period_end": b["period_end"].isoformat()}
                        for b in budgets if b["scope_value"] == n["id"]],
        })
    return {"from": start.isoformat(), "to": end.isoformat(), "items": items,
            "unattributed": unattributed}


# ── Approval chains ──────────────────────────────────────────────────────────

def _invalid(field: str, problem: str, message: str) -> AppError:
    return AppError("approval_chain_invalid", message, status_code=422,
                    params={"field": field, "problem": problem})


def _check_level(raw: Any, at: str) -> None:
    """One level as written by a client, checked field by field so the answer
    says WHERE it is wrong."""
    if not isinstance(raw, dict):
        raise _invalid(at, "not_an_object", "A level must be an object")
    kind = raw.get("kind")
    if kind == "role":
        role = raw.get("role")
        if not (isinstance(role, str) and role in core.ROLE_RANK):
            raise _invalid(f"{at}.role", "role", "A role level takes the role admin or analyst")
    elif kind == "users":
        ids = raw.get("user_ids")
        if not (isinstance(ids, list) and ids and len(ids) <= core.MAX_USERS_PER_LEVEL
                and all(isinstance(i, str) and i for i in ids)):
            raise _invalid(f"{at}.user_ids", "user_ids",
                           "A named level takes between 1 and 20 user ids")
    else:
        raise _invalid(f"{at}.kind", "kind", "A level is a role or a list of named users")


def _to_float(v: Any) -> float:
    if isinstance(v, bool):
        return float("nan")
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v.strip())
        except ValueError:
            return float("nan")
    return float("nan")


def check_bands(raw: list) -> list[dict]:
    """The bands as the evaluator wants them, or the first thing wrong with
    them. Amounts are rounded to cents; two bands may not collapse onto one."""
    out: list[dict] = []
    seen: list[float] = []
    for i, b in enumerate(raw):
        at = f"bands[{i}]"
        if not isinstance(b, dict):
            raise _invalid(at, "not_an_object", "A band must be an object")
        m = _to_float(b.get("min_amount"))
        if m != m or m in (float("inf"), float("-inf")) or not 0.0 <= m <= MAX_AMOUNT:
            raise _invalid(f"{at}.min_amount", "min_amount",
                           "A band starts at an amount between 0 and 1,000,000,000,000")
        m = round(m * 100.0) / 100.0
        if m in seen:
            raise _invalid(f"{at}.min_amount", "duplicate", "Two bands start at the same amount")
        seen.append(m)
        levels = b.get("levels")
        if not isinstance(levels, list):
            raise _invalid(f"{at}.levels", "levels", "A band needs its levels")
        if not levels or len(levels) > core.MAX_LEVELS:
            raise _invalid(f"{at}.levels", "levels", "A band takes between 1 and 5 levels")
        canon = []
        for j, lvl in enumerate(levels):
            _check_level(lvl, f"{at}.levels[{j}]")
            canon.append(core.normalize_level(lvl))
        out.append({"min_amount": m, "levels": canon})
    out.sort(key=lambda b: b["min_amount"])
    # The evaluator is the judge: anything it would refuse is refused here too.
    if core._chain_valid({"id": "probe", "cost_center_id": None, "active": True, "bands": out}) is None:
        raise _invalid("bands", "bands", "The bands are not valid")
    return out


def check_named_users(tenant_id: str, bands: list[dict]) -> None:
    """Every named user must be an active admin or analyst of THIS tenant."""
    ids = sorted({i for b in bands for lvl in b["levels"] for i in lvl.get("user_ids", [])})
    if not ids:
        return
    good = {r["id"] for r in query(
        """SELECT id FROM users WHERE tenant_id = %s AND id = ANY(%s) AND status = 'active'
              AND role IN ('admin', 'analyst')""", (tenant_id, ids))}
    bad = next((i for i in ids if i not in good), None)
    if bad is not None:
        raise AppError("approval_chain_user_invalid",
                       "A named approver must be an active admin or analyst of this company",
                       status_code=422, params={"user_id": bad})


def longest_band(bands: list[dict]) -> int:
    return max((len(b["levels"]) for b in bands), default=0)


def chains_json(tenant_id: str, only: Optional[str] = None) -> list[dict]:
    chains = query(
        """SELECT c.id, c.name, c.cost_center_id, c.active, c.created_at, c.updated_at,
                  cc.code AS cc_code, cc.name AS cc_name
             FROM approval_chains c
             LEFT JOIN cost_centers cc ON cc.id = c.cost_center_id AND cc.tenant_id = c.tenant_id
            WHERE c.tenant_id = %s AND (%s::text IS NULL OR c.id = %s)
            ORDER BY (c.cost_center_id IS NOT NULL), lower(cc.code), c.created_at, c.id""",
        (tenant_id, only, only))
    bands = query("SELECT chain_id, min_amount, levels FROM approval_chain_bands "
                  "WHERE tenant_id = %s ORDER BY min_amount", (tenant_id,))
    people = query(f"SELECT id, {PERSON} AS name FROM users WHERE tenant_id = %s", (tenant_id,))
    name_of = {p["id"]: p["name"] for p in people}

    def view_level(lvl: Any) -> Any:
        if isinstance(lvl, dict) and lvl.get("kind") == "users":
            ids = lvl.get("user_ids")
            ids_list = ids if isinstance(ids, list) else []
            return {"kind": "users", "user_ids": ids,
                    "users": [{"id": i, "name": name_of.get(i)} for i in ids_list
                              if isinstance(i, str)]}
        return lvl

    out = []
    for c in chains:
        bs = []
        for b in bands:
            if b["chain_id"] != c["id"]:
                continue
            lv = b["levels"]
            bs.append({"min_amount": b["min_amount"],
                       "levels": [view_level(x) for x in lv] if isinstance(lv, list) else []})
        out.append({"id": c["id"], "name": c["name"], "cost_center_id": c["cost_center_id"],
                    "cost_center_code": c["cc_code"], "cost_center_name": c["cc_name"],
                    "active": c["active"], "bands": bs,
                    "created_at": c["created_at"], "updated_at": c["updated_at"]})
    return out


def chain_view(tenant_id: str, chain_id: str) -> dict:
    items = chains_json(tenant_id, chain_id)
    if not items:
        raise chain_not_found()
    return items[0]


def list_chains(tenant_id: str) -> dict:
    items = chains_json(tenant_id)
    # Who a level can name: active admins and analysts.
    candidates = query(
        f"""SELECT id, {PERSON} AS name, role FROM users
             WHERE tenant_id = %s AND status = 'active' AND role IN ('admin', 'analyst')
             ORDER BY full_name NULLS LAST, email""", (tenant_id,))
    return {"items": items,
            "candidates": [{"id": c["id"], "name": c["name"], "role": c["role"]} for c in candidates],
            "max_levels": core.MAX_LEVELS, "max_bands": core.MAX_BANDS}


def _center_must_be_active(conn, tenant_id: str, center_id: str) -> None:
    row = query_one("SELECT active FROM cost_centers WHERE id = %s AND tenant_id = %s",
                    (center_id, tenant_id), conn=conn)
    if row is None:
        raise center_not_found()
    if not row["active"]:
        raise _inactive()


def _center_taken(center: Optional[str]) -> AppError:
    return AppError("approval_chain_center_taken",
                    "That cost center (or the default) already has an active approval chain",
                    status_code=409, params={"cost_center_id": center})


def _write_bands(conn, tenant_id: str, chain_id: str, bands: list[dict]) -> None:
    query("DELETE FROM approval_chain_bands WHERE chain_id = %s AND tenant_id = %s",
          (chain_id, tenant_id), conn=conn)
    for b in bands:
        query("INSERT INTO approval_chain_bands (tenant_id, chain_id, min_amount, levels) "
              "VALUES (%s, %s, %s, %s)",
              (tenant_id, chain_id, b["min_amount"], psycopg2.extras.Json(b["levels"])), conn=conn)


def create_chain(tenant_id: str, user_id: str, name: str, cost_center_id: Optional[str],
                 active: Optional[bool], raw_bands: list) -> tuple[str, str, int]:
    """Returns (id, name, longest band)."""
    s = _strip(name)
    if not s:
        raise _invalid("name", "blank", "The name cannot be blank")
    center = _strip(cost_center_id) or None
    is_active = True if active is None else active
    bands = check_bands(raw_bands)
    check_named_users(tenant_id, bands)
    with transaction() as conn:
        _lock(conn, tenant_id, "approval_chains")
        if center:
            _center_must_be_active(conn, tenant_id, center)
        if is_active:
            taken = query_one(
                """SELECT id FROM approval_chains WHERE tenant_id = %s AND active
                      AND COALESCE(cost_center_id, '') = COALESCE(%s, '') LIMIT 1""",
                (tenant_id, center), conn=conn)
            if taken:
                raise _center_taken(center)
        try:
            row = query_one(
                """INSERT INTO approval_chains (tenant_id, name, cost_center_id, active, created_by)
                   VALUES (%s, %s, %s, %s, %s) RETURNING id""",
                (tenant_id, s, center, is_active, user_id), conn=conn)
        except psycopg2.errors.UniqueViolation:
            raise _center_taken(center) from None
        _write_bands(conn, tenant_id, row["id"], bands)
    log.info("[approval-chain] CREATED tenant=%s id=%s by=%s", tenant_id, row["id"], user_id)
    return row["id"], s, longest_band(bands)


def update_chain(tenant_id: str, user_id: str, chain_id: str, fields: dict
                 ) -> Optional[tuple[str, Optional[int], bool]]:
    """`fields` holds only what the caller sent (name, active, bands). Returns
    (name, longest band, active) when something changed, else None."""
    new_name = None
    if "name" in fields:
        new_name = _strip(fields["name"])
        if not new_name:
            raise _invalid("name", "blank", "The name cannot be blank")
    new_bands = check_bands(fields["bands"]) if fields.get("bands") is not None else None
    if new_bands is not None:
        check_named_users(tenant_id, new_bands)
    with transaction() as conn:
        _lock(conn, tenant_id, "approval_chains")
        current = query_one(
            """SELECT id, name, cost_center_id, active FROM approval_chains
                WHERE id = %s AND tenant_id = %s FOR UPDATE""", (chain_id, tenant_id), conn=conn)
        if current is None:
            raise chain_not_found()
        name = new_name if new_name is not None else current["name"]
        active = fields["active"] if fields.get("active") is not None else current["active"]
        if active and not current["active"]:
            if current["cost_center_id"]:
                _center_must_be_active(conn, tenant_id, current["cost_center_id"])
            taken = query_one(
                """SELECT id FROM approval_chains WHERE tenant_id = %s AND active AND id <> %s
                      AND COALESCE(cost_center_id, '') = COALESCE(%s, '') LIMIT 1""",
                (tenant_id, chain_id, current["cost_center_id"]), conn=conn)
            if taken:
                raise _center_taken(current["cost_center_id"])
        renamed = name != current["name"] or active != current["active"]
        if not renamed and new_bands is None:
            return None
        try:
            query("UPDATE approval_chains SET name = %s, active = %s, updated_at = NOW() "
                  "WHERE id = %s AND tenant_id = %s", (name, active, chain_id, tenant_id), conn=conn)
        except psycopg2.errors.UniqueViolation:
            raise _center_taken(current["cost_center_id"]) from None
        if new_bands is not None:
            _write_bands(conn, tenant_id, chain_id, new_bands)
            levels: Optional[int] = longest_band(new_bands)
        else:
            rows = query("SELECT levels FROM approval_chain_bands WHERE chain_id = %s",
                         (chain_id,), conn=conn)
            counts = [len(r["levels"]) if isinstance(r["levels"], list) else 0 for r in rows]
            levels = max(counts) if counts else None
    log.info("[approval-chain] UPDATED tenant=%s id=%s by=%s", tenant_id, chain_id, user_id)
    return name, levels, active


def evaluate(tenant_id: str, cost_center_id: Optional[str], amount: Optional[float],
             escalate: bool) -> dict:
    """What the chain says about a value."""
    center = _strip(cost_center_id) or None
    return core.resolve(chains_svc.load_chains(tenant_id), chains_svc.load_centers(tenant_id),
                        center, amount, escalate)


# ── Attribution of an order ──────────────────────────────────────────────────

def _with_ancestors(centers: list[dict], center_id: str) -> list[str]:
    by_id = {c["id"]: c for c in centers}
    out: list[str] = []
    cur: Optional[str] = center_id
    while cur:
        if cur in out or len(out) > core.MAX_DEPTH:
            break
        out.append(cur)
        node = by_id.get(cur)
        cur = (node.get("parent_id") or None) if node else None
    return out


def _budget_governed(tenant_id: str, centers: list[dict], center_id: str) -> bool:
    """Is an ACTIVE cost-center budget in force on this center or one above it?"""
    ids = _with_ancestors(centers, center_id)
    return query_one(
        """SELECT 1 AS x FROM purchase_budgets
            WHERE tenant_id = %s AND scope_type = 'cost_center' AND scope_value = ANY(%s)
              AND active AND superseded_by IS NULL LIMIT 1""", (tenant_id, ids)) is not None


def set_po_cost_center(tenant_id: str, po_log_id: str, cost_center_id: Optional[str]) -> dict:
    """Attribute an order to a center (or clear it).

    What it refuses, and why:
    * a cancelled order (`po_cancelled`);
    * a SENT order, or one whose approval is pending or granted
      (`po_cost_center_locked`): the approval was granted under a chain chosen
      by the center, and the supplier already has the order;
    * moving an order into or out of a center that has a cost-center budget
      (`po_cost_center_budgeted`): the budget cap is checked when an order is
      PLACED, so re-labelling afterwards would dodge a hard cap or free a cap.

    Returns `{"po_number", "target", "target_code", "changed", "current"}`.
    """
    target = _strip(cost_center_id) or None
    po = query_one(
        """SELECT po_number, sent_at, cancelled_at, approval_status, cost_center_id
             FROM inventory_po_log WHERE id = %s AND tenant_id = %s""", (po_log_id, tenant_id))
    if po is None:
        raise AppError("po_not_found", "Purchase order not found", status_code=404)
    if po["cancelled_at"] is not None:
        raise AppError("po_cancelled", "This order was cancelled; reopen it before changing it",
                       status_code=409)
    centers = chains_svc.load_centers(tenant_id)
    target_row = None
    if target:
        target_row = query_one("SELECT id, code, active FROM cost_centers WHERE id = %s AND tenant_id = %s",
                               (target, tenant_id))
        if target_row is None:
            raise center_not_found()
        if not target_row["active"]:
            raise _inactive()
    current = po["cost_center_id"]
    if current == target:
        return {"changed": False, "current": current}
    if po["sent_at"] is not None:
        reason = "sent"
    elif po["approval_status"] in ("pending_approval", "approved"):
        reason = "approval"
    else:
        reason = None
    if reason:
        raise AppError("po_cost_center_locked",
                       "This order was already sent or is in approval; its cost center can no longer change",
                       status_code=409, params={"reason": reason})
    for c in (current, target):
        if c and _budget_governed(tenant_id, centers, c):
            raise AppError("po_cost_center_budgeted",
                           "A cost center with a budget is chosen when the order is created, not afterwards",
                           status_code=409, params={"cost_center_id": c})
    # Conditional on what we read: a send, an approval request or another
    # attribution that landed in between makes this write a no-op, not a lie.
    done = query_one(
        """UPDATE inventory_po_log SET cost_center_id = %s
            WHERE id = %s AND tenant_id = %s AND sent_at IS NULL AND cancelled_at IS NULL
              AND COALESCE(approval_status, '') NOT IN ('pending_approval', 'approved')
              AND cost_center_id IS NOT DISTINCT FROM %s
        RETURNING id""", (target, po_log_id, tenant_id, current))
    if done is None:
        raise AppError("po_cost_center_locked",
                       "This order changed while you were editing it; reload and try again",
                       status_code=409, params={"reason": "changed"})
    log.info("[po-cost-center] SET tenant=%s po=%s center=%s", tenant_id, po_log_id, target)
    return {"changed": True, "current": current, "target": target,
            "po_number": po["po_number"], "target_code": target_row["code"] if target_row else None}
