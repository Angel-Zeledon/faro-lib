"""
One rule for "is this purchase total THE total, or only a floor?".

Every money figure that adds up purchase-order lines in the tenant's currency
leaves two kinds of ordered line out:

  * a line with no unit cost (a NULL cost annuls the product), and
  * a costed line priced in another currency that had no exchange rate on the
    day the order was written (`value_base` NULL — never valued at 1.0, see
    `backend/fx/reference.py`).

Either one makes the sum a floor (printed "≥ X"), and the reader must be told how many
lines of each kind are missing. This rule used to be re-derived per screen, and
the copies drifted: /impacto and /pedidos counted both kinds, while the monthly
recap e-mail — the first place that ever flagged a partial total — counted only
the missing costs, so a month with an unconverted foreign line was mailed to the
boss as a complete total. Every reader now asks this module.

Where the counts come from:
  * per order and per set of orders, `inventory_po_log.fx_unconverted_lines`
    (written once, with the lines, by the only insert path in roi_service; lines
    are never re-priced afterwards, so it equals the line-level count) and the
    lines with `unit_cost IS NULL`;
  * where a figure splits an order (per supplier, per budget), the line-level
    predicates below.
"""

from __future__ import annotations

from typing import Iterable, Optional

# Line statuses that mean "the buyer decided to order this line".
ORDERED_LINE_STATUSES = ("approved", "modified")


def unconverted_line_sql(alias: str = "poi") -> str:
    """SQL predicate: a costed foreign-currency line with no recorded rate."""
    a = alias
    return (f"({a}.currency IS NOT NULL AND {a}.unit_cost IS NOT NULL "
            f"AND {a}.value_base IS NULL)")


def without_cost_line_sql(alias: str = "poi") -> str:
    """SQL predicate: an ordered line with no unit cost."""
    return f"({alias}.unit_cost IS NULL)"


def is_line_without_cost(line: dict) -> bool:
    return line.get("unit_cost") is None


def is_line_unconverted(line: dict) -> bool:
    """Python twin of `unconverted_line_sql`."""
    return (bool(line.get("currency")) and line.get("unit_cost") is not None
            and line.get("value_base") is None)


def count_left_out(lines: Iterable[dict]) -> tuple[int, int]:
    """(lines without cost, unconverted lines) among already-ordered lines."""
    without_cost = unconverted = 0
    for ln in lines:
        if is_line_without_cost(ln):
            without_cost += 1
        elif is_line_unconverted(ln):
            unconverted += 1
    return without_cost, unconverted


def is_value_complete(*, lines_without_cost: int, lines_unconverted: int,
                      ordered_lines: Optional[int] = None) -> bool:
    """True only when no ordered line was left out of the sum.

    `ordered_lines`, when given, is how many ordered lines the sum is over: with
    none there is nothing the figure could be complete about (a period with no
    ordered line has no total, not a complete one).
    """
    if ordered_lines is not None and ordered_lines <= 0:
        return False
    return int(lines_without_cost or 0) == 0 and int(lines_unconverted or 0) == 0


def completeness(*, lines_without_cost: int, lines_unconverted: int,
                 ordered_lines: Optional[int] = None) -> dict:
    """The rule plus the two counts it is made of, normalised to ints."""
    wc = int(lines_without_cost or 0)
    un = int(lines_unconverted or 0)
    return {
        "complete": is_value_complete(lines_without_cost=wc, lines_unconverted=un,
                                      ordered_lines=ordered_lines),
        "lines_without_cost": wc,
        "lines_unconverted": un,
    }


def floor_prefix(complete: bool) -> str:
    """What goes before a partial money figure. A symbol, not a word: it reads
    the same in every language."""
    return "" if complete else "≥ "
