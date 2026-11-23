"""What an ordered line is WORTH when the company's own controls look at it:
approval rules and chains, and purchasing budgets.

The price on a line comes from whoever wrote the order, so "no price" (or a
price of zero) must not read as "worth nothing": leaving the price out was a way
past an approval threshold and past a hard budget cap. Such a line is valued at
the cost the company has on file for the product (the highest across its
warehouses), and when there is none the line is UNKNOWN, which the callers treat
as unknown and never as zero.

The price stored on the order is untouched: this is a valuation, not a price.
`backend-rs/src/routes/po_approvals.rs` (`order_facts`) applies the same rule.
"""
from __future__ import annotations

from typing import Any, Optional

from backend.db.connection import query

# The cost on file for an unpriced line of `inventory_po_items i`, selected next
# to the line so a listing never reads it line by line. NULL for a priced line:
# the subquery does not even run for one.
CATALOGUE_COST_SQL = """(CASE WHEN i.unit_cost > 0 THEN NULL ELSE
       (SELECT MAX(s.unit_cost) FROM inventory_stock s
         WHERE s.tenant_id = i.tenant_id AND s.sku = i.sku AND s.unit_cost > 0)
     END)"""


def is_priced(unit_cost: Any) -> bool:
    return unit_cost is not None and float(unit_cost) > 0


def catalogue_costs(tenant_id: str, skus: set[str]) -> dict[str, float]:
    """{sku: cost on file}; a product with no cost is absent."""
    if not skus:
        return {}
    return {r["sku"]: float(r["cost"]) for r in query(
        """SELECT sku, MAX(unit_cost) AS cost FROM inventory_stock
            WHERE tenant_id = %s AND sku = ANY(%s) AND unit_cost > 0 GROUP BY sku""",
        (tenant_id, sorted(skus)))}


def catalogue_value(qty: Any, catalogue_cost: Any) -> Optional[float]:
    """An unpriced line at the cost on file; None when there is none."""
    qty = float(qty or 0)
    if qty <= 0:
        return 0.0
    return qty * float(catalogue_cost) if catalogue_cost is not None else None


def line_value(line: dict) -> Optional[float]:
    """A stored line (`final_qty`, `unit_cost`, `currency`, `value_base`,
    `catalogue_cost`) in the tenant's own currency; None = unknown (no cost
    anywhere, or a foreign price with no exchange rate)."""
    if is_priced(line.get("unit_cost")):
        from backend.fx.service import line_base_value
        return line_base_value(line)
    return catalogue_value(line.get("final_qty"), line.get("catalogue_cost"))
