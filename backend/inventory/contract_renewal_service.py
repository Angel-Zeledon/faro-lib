"""Renewal tracking of blanket supply contracts: the database half.

`contract_renewal.py` holds the pure arithmetic and `supply_contract_service.py`
owns the contracts; this module reads a lineage's commitments against its
schedule (the renewals list, the committed-vs-delivered comparison) and creates
the next term as a NEW DRAFT contract (see the module doc of
`contract_renewal.py` for why it is a new lineage and not a new revision).

A draft materialises nothing: the purchase maths does not move until a person
activates it through the existing status route.

Warehouse scope is the contract service's (`visible` / `require_writable`): a
scoped caller sees and renews only contracts that name one of their
warehouses; a company-wide contract is for company-wide callers only.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import Optional

import psycopg2.extras

from backend.db.connection import query, query_one, transaction
from backend.errors import AppError
from backend.inventory import contract_renewal as renewal
from backend.inventory import supply_contract_service as svc

BUCKETS = ("expired", "notice_passed", "due_soon", "upcoming")

_COLS = """s.id, s.root_id, s.revision, s.customer, s.reference, s.lines, s.period_start,
           s.period_end, s.schedule_kind, s.releases, s.tolerance_pct, s.status,
           s.warehouse_id, w.name AS warehouse_name, s.on_top_of_base, s.note,
           s.notice_days, s.auto_renew, s.renewal_lead_days, s.renewed_from_root_id"""

_FROM = """FROM supply_contracts s
           LEFT JOIN warehouses w ON w.id = s.warehouse_id AND w.tenant_id = s.tenant_id"""


def today_utc() -> date:
    return datetime.now(timezone.utc).date()


def _not_found() -> AppError:
    return AppError("supply_contract_not_found", "Contract not found", status_code=404)


def _releases(row: dict) -> list[dict]:
    return svc.expand_releases(svc._terms(row))


def _lineage_commitments(tenant_id: str, roots: list[str]) -> dict[str, list[dict]]:
    """The lineages' LIVE commitments, per root id."""
    rows = query(
        """SELECT contract_root_id, sku, contract_release_date, quantity::float8 AS quantity,
                  status, (status_changed_at AT TIME ZONE 'UTC')::date AS fulfilled_on
             FROM committed_demand
            WHERE tenant_id = %s AND contract_root_id = ANY(%s) AND contract_withdrawn_at IS NULL
            ORDER BY contract_root_id, sku, contract_release_date, id""",
        (tenant_id, roots))
    out: dict[str, list[dict]] = {}
    for r in rows:
        out.setdefault(r["contract_root_id"], []).append({
            "sku": r["sku"],
            "contract_release_date": r["contract_release_date"],
            "quantity": r["quantity"],
            "status": r["status"],
            # The fulfilment time only means something for a fulfilled row.
            "fulfilled_on": r["fulfilled_on"] if r["status"] == "fulfilled" else None,
        })
    return out


def _renewed_to(tenant_id: str, roots: list[str]) -> dict[str, str]:
    """For each root, the root of the NON-cancelled contract that renews it."""
    rows = query(
        """SELECT renewed_from_root_id, root_id FROM supply_contracts
            WHERE tenant_id = %s AND renewed_from_root_id = ANY(%s)
              AND superseded_by IS NULL AND status <> 'cancelled'
            ORDER BY created_at""", (tenant_id, roots))
    out: dict[str, str] = {}
    for r in rows:
        out.setdefault(r["renewed_from_root_id"], r["root_id"])
    return out


_SUMMARY_KEYS = ("committed_units", "due_to_date", "delivered_units", "shortfall_to_date",
                 "fill_rate_pct", "term_fill_pct", "late_deliveries", "overdue_open",
                 "fulfilled_undated")


def _summary(cmp: dict) -> dict:
    return {k: cmp.get(k) for k in _SUMMARY_KEYS}


def _leads(row: dict) -> list[int]:
    return renewal.effective_lead_days(row.get("renewal_lead_days"))


def renewals_list(tenant_id: str, scope: Optional[frozenset], within_days: int,
                  bucket: Optional[str]) -> dict:
    today = today_utc()
    rows = query(
        f"""SELECT {_COLS} {_FROM}
             WHERE s.tenant_id = %s AND s.superseded_by IS NULL AND s.status = 'active'
             ORDER BY s.period_end, s.customer, s.root_id""", (tenant_id,))
    contracts = [r for r in rows if svc.visible(scope, r.get("warehouse_name"))]
    roots = [c["root_id"] for c in contracts]
    commitments = _lineage_commitments(tenant_id, roots) if roots else {}
    renewed = _renewed_to(tenant_id, roots) if roots else {}

    hidden_renewed = later = filtered_out = 0
    items = []
    for c in contracts:
        # Renewed contracts are done; they are counted, never silently dropped.
        if c["root_id"] in renewed:
            hidden_renewed += 1
            continue
        leads = _leads(c)
        view = renewal.renewal_view(c["period_end"], c["notice_days"], c["auto_renew"], leads, today)
        if view["days_to_expiry"] > within_days:
            later += 1
            continue
        if bucket is not None and view["bucket"] != bucket:
            filtered_out += 1
            continue
        cmp = renewal.commitment_comparison(_releases(c), commitments.get(c["root_id"], []), today)
        stored = c.get("renewal_lead_days")
        items.append({
            "root_id": c["root_id"],
            "revision": c["revision"],
            "customer": c["customer"],
            "reference": c["reference"],
            "status": c["status"],
            "warehouse_id": c["warehouse_id"],
            "warehouse_name": c["warehouse_name"],
            "period_start": c["period_start"].isoformat(),
            "period_end": c["period_end"].isoformat(),
            "renewal": view,
            "renewal_lead_days": None if stored is None else [int(x) for x in stored],
            "renewal_lead_days_effective": leads,
            "renewal_lead_days_is_default": stored is None,
            "comparison": _summary(cmp),
        })
    return {
        "today": today.isoformat(),
        "within_days": within_days,
        "default_lead_days": list(renewal.DEFAULT_LEAD_DAYS),
        "items": items,
        "later_count": later,
        "hidden_renewed": hidden_renewed,
        "filtered_out_by_bucket": filtered_out,
    }


def _current(tenant_id: str, root_id: str, conn=None, lock: bool = False) -> dict:
    row = query_one(
        f"""SELECT {_COLS} {_FROM}
             WHERE s.tenant_id = %s AND s.root_id = %s AND s.superseded_by IS NULL
             {'FOR UPDATE OF s' if lock else ''}""", (tenant_id, root_id), conn=conn)
    if not row:
        raise _not_found()
    return row


def comparison(tenant_id: str, scope: Optional[frozenset], root_id: str) -> dict:
    c = _current(tenant_id, root_id)
    if not svc.visible(scope, c.get("warehouse_name")):
        svc.require_writable(scope, c.get("warehouse_name"))   # raises the right 403
    today = today_utc()
    commitments = _lineage_commitments(tenant_id, [root_id]).get(root_id, [])
    cmp = renewal.commitment_comparison(_releases(c), commitments, today)
    leads = _leads(c)
    view = (renewal.renewal_view(c["period_end"], c["notice_days"], c["auto_renew"], leads, today)
            if c["status"] == "active" else None)
    renewed = _renewed_to(tenant_id, [root_id])
    total_days = (c["period_end"] - c["period_start"]).days + 1
    elapsed = min(max((today - c["period_start"]).days + 1, 0), total_days)
    return {
        "root_id": c["root_id"],
        "revision": c["revision"],
        "customer": c["customer"],
        "reference": c["reference"],
        "status": c["status"],
        "warehouse_name": c["warehouse_name"],
        "period_start": c["period_start"].isoformat(),
        "period_end": c["period_end"].isoformat(),
        "tolerance_pct": float(c["tolerance_pct"]),
        "today": today.isoformat(),
        "term_days": total_days,
        "elapsed_days": elapsed,
        "renewal": view,
        "renewal_lead_days_effective": leads,
        "renewal_lead_days_is_default": c.get("renewal_lead_days") is None,
        "renewed_to_root_id": renewed.get(root_id),
        "renewed_from_root_id": c.get("renewed_from_root_id"),
        "comparison": cmp,
    }


def renew(tenant_id: str, user_id: str, scope: Optional[frozenset], root_id: str,
          expected_revision: int) -> dict:
    """The next term of a contract, as a new draft contract of its own lineage."""
    today = today_utc()
    with transaction() as conn:
        # The row lock is what serialises two people pressing Renew at once.
        cur = _current(tenant_id, root_id, conn=conn, lock=True)
        svc.require_writable(scope, cur.get("warehouse_name"))
        if int(cur["revision"]) != expected_revision:
            raise AppError("supply_contract_stale",
                           "Somebody changed this contract meanwhile; reload it and try again",
                           status_code=409, params={"revision": cur["revision"]})
        if cur["status"] not in renewal.RENEWABLE_STATUSES:
            raise AppError("supply_contract_renewal_status_invalid",
                           "Only an active or closed contract can be renewed",
                           status_code=409, params={"status": cur["status"]})
        existing = query_one(
            """SELECT root_id FROM supply_contracts
                WHERE tenant_id = %s AND renewed_from_root_id = %s
                  AND superseded_by IS NULL AND status <> 'cancelled'
                ORDER BY created_at LIMIT 1""", (tenant_id, root_id), conn=conn)
        if existing:
            raise AppError("supply_contract_already_renewed", "This contract was already renewed",
                           status_code=409, params={"renewed_root_id": existing["root_id"]})

        terms = svc._terms(cur)
        new_start, new_end, shifted = renewal.renewal_terms(
            terms["period_start"], terms["period_end"], terms["releases"])
        if new_end < today:
            # Activating it would turn every release of the new term into an
            # overdue commitment at once. The next contract is made by hand,
            # with dates somebody chose.
            raise AppError("supply_contract_renewal_period_elapsed",
                           "The renewed term already ended; create the next contract by hand",
                           status_code=422,
                           params={"period_start": new_start.isoformat(),
                                   "period_end": new_end.isoformat()})
        new_terms = dict(terms)
        new_terms["period_start"] = new_start
        new_terms["period_end"] = new_end
        new_terms["releases"] = shifted
        new_terms["renewed_from_root_id"] = root_id
        new_id = uuid.uuid4().hex                  # the first revision names the lineage
        svc._insert_revision(conn, new_id, tenant_id, user_id, new_id, 1, new_terms, "draft")

    lines = list(cur.get("lines") or [])
    return {
        "customer": cur["customer"],
        "lines": len(lines),
        "new_id": new_id,
        "period_start": new_start,
        "period_end": new_end,
        "schedule_kind": cur["schedule_kind"],
        "releases": None if shifted is None else len(shifted),
        "prices_carried": any(ln.get("unit_price") is not None for ln in lines),
    }
