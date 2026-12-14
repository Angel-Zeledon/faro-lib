"""Reads the rows the outlook needs and hands plain numbers to `core`.

One pass per request, never per SKU. Everything here is a SELECT; the rules that
decide anything live in `core`. Where a number already has an owner this reads
it the way that owner does, and says so:

* which commitments exist and who may see them: `committed_demand_service.
  list_for_tenant` (open rows, a warehouse-scoped caller sees only their own);
* stock: summed over the caller's warehouses like `annotate_risk`; a SKU with no
  stock row has no figure (None, not 0);
* what is on its way: `service.get_incoming_detail` (open purchase-order lines
  `approved`/`modified` on a receivable, uncancelled order; transfers in transit
  credited to the destination), but read per LINE so a line the supplier
  promised a date for keeps its own date;
* the date of a purchase-order line: `reception_service.get_overdue_receptions`
  (an accepted supplier promise, else the send date + the supplier's lead time
  learned from real receptions or declared on the supplier card);
* the lead time of a NEW order for a SKU: `optimizer_service.
  resolve_planning_inputs` (learned from the supplier's receptions > set on the
  SKU > supplier / category / global rule). The system default of 15 days is NOT
  used: it is an assumption.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any, Optional

from backend.auth import warehouse_scope as wscope
from backend.auth.guards import CurrentUser
from backend.db.connection import query
from backend.fulfillment import core, money
from backend.inventory.reception_service import order_clock
from backend.inventory.stock_defaults_service import index_key
from backend.inventory.supplier_key import supplier_key
from backend.inventory.roi_service import format_po_number
from backend.inventory.warehouse_service import name_precedence_key


def day_number(d: date) -> int:
    return d.toordinal()


def day_to_date(n: Optional[int]) -> Optional[date]:
    if n is None:
        return None
    try:
        return date.fromordinal(n)
    except (ValueError, OverflowError):
        return None


@dataclass
class CommitmentRow:
    id: str
    sku: str
    warehouse_id: Optional[str]
    delivery_date: date
    quantity: float
    probability: float
    customer: Optional[str]
    on_top_of_base: bool
    note: Optional[str]
    source: str
    contract_root_id: Optional[str]
    contract_reference: Optional[str]
    contract_customer: Optional[str]
    # What the contract that materialised this row says its SKU costs the
    # customer (money at risk); absent for a manual commitment.
    contract_price: tuple = money.CONTRACT_ABSENT


@dataclass
class SkuReport:
    stock: Optional[float] = None
    stock_rows: list[dict] = field(default_factory=list)
    supplier: Optional[str] = None
    # `inventory_stock.sale_price` / `unit_cost` of the representative warehouse
    # row (the one lead times read), when set.
    sale_price: Optional[float] = None
    unit_cost: Optional[float] = None
    lead: Optional[tuple[int, str]] = None
    arrivals: list[dict] = field(default_factory=list)
    meta: list[dict] = field(default_factory=list)
    # Row indexes into `Loaded.rows`, in served order (earliest delivery first).
    served: list[int] = field(default_factory=list)
    # One outcome per entry of `served`.
    outcomes: list[dict] = field(default_factory=list)


@dataclass
class Loaded:
    today: date
    rows: list[CommitmentRow] = field(default_factory=list)
    reports: dict[str, SkuReport] = field(default_factory=dict)
    # "company" or "warehouses": whose stock and arrivals the verdicts used.
    scope_label: str = "company"

    def outcome_of(self, row_index: int) -> Optional[tuple[SkuReport, int]]:
        report = self.reports.get(self.rows[row_index].sku)
        if report is None or row_index not in report.served:
            return None
        return report, report.served.index(row_index)


def _lower_strip(s: str) -> str:
    """Category / warehouse keys: trimmed, lower-case."""
    return s.strip().lower()


def _sup_key(s: Optional[str]) -> str:
    """Supplier keys: the shared `supplier_key` normaliser."""
    return supplier_key(s)


def _in_scope(names: Optional[frozenset[str]], warehouse: Optional[str]) -> bool:
    if names is None:
        return True
    target = wscope._fold(wscope.effective_name(warehouse))
    return any(wscope._fold(n) == target for n in names)


def load(user: CurrentUser, today: date) -> Loaded:
    tenant_id = user.tenant_id
    scope_names = wscope.scope_names(user)
    scope_ids = wscope.scope_warehouse_ids(user)
    loaded = Loaded(today=today, scope_label="warehouses" if scope_names is not None or scope_ids is not None
                    else "company")

    # -- Commitments --------------------------------------------------------
    if scope_ids is not None and not scope_ids:
        return loaded
    rows = query(
        """SELECT c.id, c.sku, c.warehouse_id, c.delivery_date, c.quantity::float8 AS quantity,
                  c.probability::float8 AS probability, c.customer, c.on_top_of_base, c.note, c.source,
                  c.contract_root_id, c.contract_id, sc.reference AS contract_reference,
                  sc.customer AS contract_customer
             FROM committed_demand c
             LEFT JOIN supply_contracts sc
                    ON sc.tenant_id = c.tenant_id AND sc.root_id = c.contract_root_id AND sc.superseded_by IS NULL
            WHERE c.tenant_id = %s AND c.status = 'open'
              AND (%s::text[] IS NULL OR c.warehouse_id = ANY(%s))
            ORDER BY c.delivery_date, c.created_at, c.id""",
        (tenant_id, sorted(scope_ids) if scope_ids is not None else None,
         sorted(scope_ids) if scope_ids is not None else None))
    contract_ids: list[Optional[str]] = []
    for r in rows:
        loaded.rows.append(CommitmentRow(
            id=r["id"], sku=r["sku"], warehouse_id=r["warehouse_id"], delivery_date=r["delivery_date"],
            quantity=r["quantity"], probability=r["probability"], customer=r["customer"],
            on_top_of_base=r["on_top_of_base"], note=r["note"], source=r["source"],
            contract_root_id=r["contract_root_id"], contract_reference=r["contract_reference"],
            contract_customer=r["contract_customer"]))
        contract_ids.append(r["contract_id"])
    if not loaded.rows:
        return loaded
    _apply_contract_prices(tenant_id, loaded.rows, contract_ids)
    skus = list(dict.fromkeys(r.sku for r in loaded.rows))

    # -- Stock, summed over the caller's warehouses -------------------------
    raw: list[dict] = []
    for r in query(
            """SELECT sku, warehouse, current_stock::float8 AS current_stock, supplier, category,
                      lead_time_days, lead_time_set_by, sale_price::float8 AS sale_price,
                      unit_cost::float8 AS unit_cost
                 FROM inventory_stock WHERE tenant_id = %s AND sku = ANY(%s) ORDER BY sku, warehouse""",
            (tenant_id, skus)):
        warehouse = r["warehouse"] or ""
        if not _in_scope(scope_names, warehouse):
            continue
        raw.append({
            "sku": r["sku"], "warehouse": warehouse, "current_stock": r["current_stock"],
            "supplier": r["supplier"], "category": r["category"],
            "lead_time_days": r["lead_time_days"],
            "lead_time_declared": bool(r["lead_time_set_by"]),
            "sale_price": r["sale_price"], "unit_cost": r["unit_cost"],
        })
    default_wh = wscope._tenant_default(tenant_id)

    # -- Lead-time evidence and rules (one read each) -----------------------
    learned = _learned_lead_times(tenant_id)
    primary = _primary_suppliers(tenant_id, skus)
    rules = _lead_rules(tenant_id)
    cards = _supplier_cards(tenant_id)

    # -- Arrivals -----------------------------------------------------------
    day_today = day_number(today)
    po_lines = _open_po_lines(tenant_id, skus)
    promises = _accepted_promises(tenant_id, po_lines)
    transfers = _transfers_in_transit(tenant_id, skus)

    for sku in skus:
        per_wh = [s for s in raw if s["sku"] == sku]
        stock_rows = [{"warehouse": s["warehouse"], "current_stock": s["current_stock"]} for s in per_wh]
        stock: Optional[float] = None
        if per_wh:
            t = 0.0
            for s in per_wh:
                t += s["current_stock"]
            stock = t
        supplier: Optional[str] = None
        lead = None
        sale_price = unit_cost = None
        if per_wh:
            rep = min(per_wh, key=lambda s: (s["warehouse"] != default_wh,) + tuple(name_precedence_key(s["warehouse"])))
            sale_price, unit_cost = rep["sale_price"], rep["unit_cost"]
            supplier = rep["supplier"] or primary.get(sku) or None
            rule = _rule_hit(rules, supplier, rep["category"])
            learned_avg = None
            if supplier is not None:
                obs = learned.get(_sup_key(supplier))
                if obs is not None and obs[1] >= core.MIN_LEAD_TIME_OBSERVATIONS:
                    learned_avg = obs[0]
            lead = core.sku_lead_days(rep["lead_time_days"], rep["lead_time_declared"], rule, learned_avg)

        # Arrivals of this SKU inside the caller's scope.
        arrivals: list[dict] = []
        meta: list[dict] = []
        for line in (l for l in po_lines if l["sku"] == sku):
            if not _in_scope(scope_names, line["warehouse"]) or line["qty"] <= 0.0:
                continue
            name = (line["supplier"] or "").strip() or None
            po_lead = None
            if name is not None:
                key = _sup_key(name)
                obs = learned.get(key)
                card = cards.get(key)
                po_lead = core.po_lead_days(obs[0] if obs else None, obs[1] if obs else 0,
                                            card[0] if card else None, card[1] if card else False)
            # From the day the supplier got the order (reception_service.order_clock).
            generated = day_number(order_clock(line).date())
            promise = promises.get(line["item_id"])
            a = core.po_line_arrival(generated, po_lead, day_number(promise) if promise else None, day_today)
            arrivals.append({"day": a["day"], "qty": line["qty"], "kind": "po"})
            meta.append({
                "kind": "po", "reference": format_po_number(line["po_number"], line["po_id"]),
                "supplier": name, "warehouse": wscope.effective_name(line["warehouse"]),
                "qty": line["qty"], "source": a["source"], "expected_day": a["expected_day"],
                "source_id": line["po_id"],
            })
        for t in (t for t in transfers if t["sku"] == sku):
            if not _in_scope(scope_names, t["to_warehouse"]) or t["qty"] <= 0.0:
                continue
            arrivals.append({"day": day_today, "qty": t["qty"], "kind": "transfer"})
            meta.append({
                "kind": "transfer", "reference": t["from_warehouse"], "supplier": None,
                "warehouse": t["to_warehouse"], "qty": t["qty"], "source": "transfer",
                "expected_day": day_today, "source_id": t["transfer_id"],
            })

        idx = [i for i, r in enumerate(loaded.rows) if r.sku == sku]
        commitments = [{"id": loaded.rows[i].id, "delivery_day": day_number(loaded.rows[i].delivery_date),
                        "quantity": loaded.rows[i].quantity, "probability": loaded.rows[i].probability}
                       for i in idx]
        outcomes = core.evaluate_sku(commitments, stock, lead[0] if lead else None, arrivals, day_today)
        # `evaluate_sku` returns served order; map each outcome back to its row.
        by_id = {loaded.rows[i].id: i for i in idx}
        served = [by_id[o["id"]] for o in outcomes]
        loaded.reports[sku] = SkuReport(stock=stock, stock_rows=stock_rows, supplier=supplier,
                                        sale_price=sale_price, unit_cost=unit_cost, lead=lead,
                                        arrivals=arrivals, meta=meta, served=served, outcomes=outcomes)
    return loaded


def _apply_contract_prices(tenant_id: str, rows: list[CommitmentRow], contract_ids: list[Optional[str]]) -> None:
    """The unit price each contract-sourced commitment carries: the line of ITS
    contract revision (`committed_demand.contract_id`) for its SKU."""
    ids = list(dict.fromkeys(c for c in contract_ids if c))
    if not ids:
        return
    lines_of = {r["id"]: r["lines"] for r in query(
        "SELECT id, lines FROM supply_contracts WHERE tenant_id = %s AND id = ANY(%s)", (tenant_id, ids))}
    for row, cid in zip(rows, contract_ids):
        if cid and cid in lines_of:
            row.contract_price = contract_line_price(lines_of[cid], row.sku)


def contract_line_price(lines: Any, sku: str) -> tuple:
    """The price of `sku` on a contract's `lines` ([{sku, total_quantity,
    unit_price}]). Lines name each SKU once; if one names it twice with different
    prices, or a price that is not a number, the answer is a conflict (money
    then says "not available")."""
    if not isinstance(lines, list):
        return money.CONTRACT_ABSENT
    found: Optional[float] = None
    for line in lines:
        if not isinstance(line, dict) or line.get("sku") != sku:
            continue
        v = line.get("unit_price")
        if v is None:
            continue
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            return money.CONTRACT_CONFLICT
        p = float(v)
        if found is not None and found != p:
            return money.CONTRACT_CONFLICT
        found = p
    return money.CONTRACT_ABSENT if found is None else money.contract_set(found)


# -- Lead-time reads -----------------------------------------------------------

def _learned_lead_times(tenant_id: str) -> dict[str, tuple[float, int]]:
    """`{lower(supplier): (average days, receptions)}`."""
    out: dict[str, tuple[float, int]] = {}
    # Weighted toward recent receptions, like every planning read.
    from backend.inventory.lead_time_stats import supplier_lead_time_stats
    for name, (mean, _std, n) in supplier_lead_time_stats(tenant_id).items():
        out[name] = (mean, n)
    return out


def _primary_suppliers(tenant_id: str, skus: list[str]) -> dict[str, str]:
    """`supplier_service.get_primary_suppliers_map`: first row per SKU."""
    out: dict[str, str] = {}
    for r in query(
            """SELECT ss.sku, s.name AS supplier_name
                 FROM sku_suppliers ss JOIN suppliers s ON s.id = ss.supplier_id
                WHERE ss.tenant_id = %s AND ss.is_primary = TRUE AND s.active = TRUE AND ss.sku = ANY(%s)
                ORDER BY ss.is_primary DESC, ss.created_at ASC, ss.supplier_id ASC""", (tenant_id, skus)):
        out.setdefault(r["sku"], r["supplier_name"])
    return out


def _supplier_cards(tenant_id: str) -> dict[str, tuple[int, bool]]:
    """lower(name) -> (declared lead time, declared flag), ACTIVE suppliers only:
    `supplier_service.get_supplier_by_name`, what `_effective_lead_time` reads."""
    out: dict[str, tuple[int, bool]] = {}
    for r in query("SELECT name, lead_time_days, lead_time_set_by FROM suppliers "
                   "WHERE tenant_id = %s AND active = TRUE ORDER BY name", (tenant_id,)):
        if r["lead_time_days"] is not None:
            out.setdefault(_sup_key(r["name"]), (int(r["lead_time_days"]), bool(r["lead_time_set_by"])))
    return out


@dataclass
class _LeadRules:
    # scope -> key -> days / None (a rule that says nothing about it).
    supplier: dict[str, Optional[int]] = field(default_factory=dict)
    category: dict[str, Optional[int]] = field(default_factory=dict)
    # (present, days)
    global_rule: tuple[bool, Optional[int]] = (False, None)


def _lead_rules(tenant_id: str) -> _LeadRules:
    """`stock_defaults_service.build_rule_index`, for the lead-time field only."""
    rules = _LeadRules()
    # The supplier card's own lead time counts as a supplier rule, DEACTIVATED
    # suppliers included; only a declared one (`lead_time_set_by`), first writer
    # wins, active first.
    for r in query(
            """SELECT name, lead_time_days FROM suppliers
                WHERE tenant_id = %s AND lead_time_days IS NOT NULL AND lead_time_set_by IS NOT NULL
                ORDER BY COALESCE(active, TRUE) DESC""", (tenant_id,)):
        key = _sup_key(r["name"])
        if key:
            rules.supplier.setdefault(key, int(r["lead_time_days"]))
    for r in query("SELECT scope_type, scope_value, lead_time_days FROM stock_defaults "
                   "WHERE tenant_id = %s ORDER BY scope_type, scope_value", (tenant_id,)):
        scope = r["scope_type"]
        key = index_key(scope, r["scope_value"])
        days = int(r["lead_time_days"]) if r["lead_time_days"] is not None else None
        if scope == "supplier":
            # Merged over the card: a rule that leaves the lead time empty keeps the card's.
            if key in rules.supplier:
                days = days if days is not None else rules.supplier[key]
            rules.supplier[key] = days
        elif scope == "category":
            rules.category[key] = days
        elif scope == "global":
            rules.global_rule = (True, days)
    return rules


def _rule_hit(rules: _LeadRules, supplier: Optional[str], category: Optional[str]) -> Optional[int]:
    """`stock_defaults_service._rule_hit` for the lead-time field: the narrowest
    rule that has a value; a rule without one falls through."""
    s = _sup_key(supplier)
    if s and rules.supplier.get(s) is not None:
        return rules.supplier[s]
    c = _lower_strip(category or "")
    if c and rules.category.get(c) is not None:
        return rules.category[c]
    return rules.global_rule[1]


# -- Arrival reads --------------------------------------------------------------

def _open_po_lines(tenant_id: str, skus: list[str]) -> list[dict]:
    rows = query(
        """SELECT poi.id AS item_id, poi.sku, poi.warehouse, poi.supplier,
                  GREATEST(poi.final_qty - COALESCE(poi.received_qty, 0), 0)::float8 AS qty,
                  pol.id AS po_id, pol.po_number, pol.generated_at, pol.sent_at
             FROM inventory_po_items poi
             JOIN inventory_po_log pol ON pol.id = poi.po_log_id
            WHERE poi.tenant_id = %s AND pol.tenant_id = %s
              AND pol.reception_status IN ('pending', 'partial', 'not_received')
              AND pol.cancelled_at IS NULL
              AND poi.status IN ('approved', 'modified')
              AND poi.sku = ANY(%s)
            ORDER BY pol.po_number NULLS LAST, pol.id, poi.id""", (tenant_id, tenant_id, skus))
    return [r for r in rows if isinstance(r["generated_at"], datetime)]


def _accepted_promises(tenant_id: str, lines: list[dict]) -> dict[str, date]:
    """`po_confirmation_service.accepted_promises`, keyed by line: the promised
    date of a line whose LATEST supplier answer is a change a person accepted."""
    po_ids = sorted({l["po_id"] for l in lines})
    if not po_ids:
        return {}
    out: dict[str, date] = {}
    for r in query(
            """SELECT c.po_item_id, c.promised_date
                 FROM po_confirmation_acceptances a
                 JOIN po_line_confirmations c ON c.id = a.confirmation_id
                 JOIN po_confirmation_requests r ON r.id = c.request_id
                WHERE a.tenant_id = %s AND c.po_log_id = ANY(%s)
                  AND c.status = 'changed' AND c.promised_date IS NOT NULL
                  AND c.revision = (SELECT MAX(c2.revision) FROM po_line_confirmations c2
                                     WHERE c2.request_id = c.request_id AND c2.po_item_id = c.po_item_id)""",
            (tenant_id, po_ids)):
        out[r["po_item_id"]] = r["promised_date"]
    return out


def _transfers_in_transit(tenant_id: str, skus: list[str]) -> list[dict]:
    rows = query(
        """SELECT tri.sku, trl.to_warehouse, trl.from_warehouse, trl.id AS transfer_id,
                  SUM(GREATEST(tri.qty_sent - COALESCE(tri.qty_received, 0), 0))::float8 AS qty
             FROM inventory_transfer_items tri
             JOIN inventory_transfer_log trl ON trl.id = tri.transfer_id
            WHERE tri.tenant_id = %s AND trl.status IN ('in_transit', 'partial') AND tri.sku = ANY(%s)
            GROUP BY tri.sku, trl.to_warehouse, trl.id, trl.from_warehouse
            ORDER BY trl.id""", (tenant_id, skus))
    return [{"sku": r["sku"], "to_warehouse": r["to_warehouse"], "from_warehouse": r["from_warehouse"],
             "transfer_id": r["transfer_id"], "qty": r["qty"] if r["qty"] is not None else 0.0} for r in rows]
