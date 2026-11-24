"""What an ordered line is WORTH when the company's own controls look at it:
approval rules and chains, and purchasing budgets.

The price on a line comes from whoever wrote the order, so "no price" (or a
price of zero) must not read as "worth nothing": leaving the price out was a way
past an approval threshold and past a hard budget cap. Such a line is valued at
the cost the company has on file for the product (the highest across its
warehouses), and when there is none the line is UNKNOWN, which the callers treat
as unknown and never as zero.

A price far below the cost on file reads the same way: typing 0.01 was the
other way past a threshold. Under `TOKEN_PRICE_SHARE` of that cost the line is
valued at the cost. A real bargain that deep only means somebody looks at it.
An order already received counts against a budget at its own prices.

The price stored on the order is untouched: this is a valuation, not a price.
`backend-rs/src/routes/po_approvals.rs` (`order_facts`) applies the same rule.
"""
from __future__ import annotations

from typing import Any, Optional

from backend.db.connection import query

# The cost on file of a line of `inventory_po_items i`, selected next to the line
# so a listing never reads it line by line.
CATALOGUE_COST_SQL = """(SELECT MAX(s.unit_cost) FROM inventory_stock s
         WHERE s.tenant_id = i.tenant_id AND s.sku = i.sku AND s.unit_cost > 0)"""

TOKEN_PRICE_SHARE = 0.5


def at_least_token(value: Optional[float], qty: Any, catalogue_cost: Any) -> Optional[float]:
    """`value` as the controls count it: the cost on file when the price is a
    token one (see the module docstring)."""
    if value is None or catalogue_cost is None:
        return value
    floor = float(qty or 0) * float(catalogue_cost)
    return floor if value < floor * TOKEN_PRICE_SHARE else value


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
        return at_least_token(line_base_value(line), line.get("final_qty"), line.get("catalogue_cost"))
    return catalogue_value(line.get("final_qty"), line.get("catalogue_cost"))
