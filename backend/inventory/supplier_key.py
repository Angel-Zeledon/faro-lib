"""
One way to compare supplier names (supply-chain audit 2026-12-13, S2).

The supplier on a stock row is free text typed or imported by the buyer; the
supplier card, the receptions and the order book carry their own spelling of
the same company. Lookups used to match on `LOWER(name)`, so "Distribuidora
Pérez " on a product and "distribuidora perez" on the card were two different
suppliers: the declared lead-time spread, the learned lead time and the order
cadence silently did not reach the product, and its cushion was sized on
nothing. Both sides of every such lookup go through `supplier_key`.
"""
from __future__ import annotations

import unicodedata
from typing import Mapping, Optional, TypeVar

V = TypeVar("V")


def supplier_key(name: Optional[str]) -> str:
    """Trimmed, inner whitespace collapsed, accents stripped, casefolded.
    "" for no name."""
    if not name:
        return ""
    decomposed = unicodedata.normalize("NFKD", str(name))
    bare = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(bare.split()).casefold()


def by_supplier_key(mapping: Mapping[str, V]) -> dict[str, V]:
    """`mapping` re-keyed by `supplier_key`. Two spellings of one supplier
    collapse to one entry; the first name in sorted order wins, so the result
    does not depend on the order the database returned the rows in."""
    out: dict[str, V] = {}
    for name in sorted(mapping):
        key = supplier_key(name)
        if key and key not in out:
            out[key] = mapping[name]
    return out
