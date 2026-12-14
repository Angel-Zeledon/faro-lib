"""
One way to compare supplier names (supply-chain audit 2026-12-13, S2).

The supplier on a stock row is free text typed or imported by the buyer; the
supplier card, the receptions and the order book carry their own spelling of
the same company. Lookups used to match on `LOWER(name)`, so "Distribuidora
Pérez S.A. " on a product and "distribuidora perez SA" on the card were two different
suppliers: the declared lead-time spread, the learned lead time and the order
cadence silently did not reach the product, and its cushion was sized on
nothing. Both sides of every such lookup go through `supplier_key`.
"""
from __future__ import annotations

from typing import Mapping, Optional, TypeVar

from forecasting_core.contract.formats import normalise_key

V = TypeVar("V")


def supplier_key(name: Optional[str]) -> str:
    """Accents stripped, dots and commas dropped ("S.A." == "SA"), whitespace
    trimmed and collapsed, casefolded. "" for no name.

    Only "other" punctuation (Unicode Po: . , ; : ' and the like) is dropped,
    and dropped rather than turned into a space, so "S.A." and "SA" agree;
    "S. A." keeps its space and stays "s a". Dashes, brackets and the rest
    stay: "Andina-Norte" is a name, not a typo of "AndinaNorte"."""
    # One definition for the whole product lives in ForecastingCore. Suffixes stay in
    # the key here ("acme sa"): every stored join key was built that way (golden unchanged).
    return normalise_key(name, "name", strip_legal_suffix=False)


# The same normaliser serves every free-text name used as a join key (suppliers,
# warehouses, stores): one definition of "the same name".
name_key = supplier_key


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


def display_spelling(current: Optional[str], other: Optional[str]) -> str:
    """The spelling shown for a supplier seen under several: the alphabetically
    first, so every screen (scorecard, drift alerts) names it the same way
    whatever order its rows arrive in."""
    if not current:
        return other or ""
    return min(current, other) if other else current
