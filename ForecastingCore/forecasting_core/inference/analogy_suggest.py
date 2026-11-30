"""Suggest reference products for a new product (the input of a forecast by analogy).

`analogy.py` turns "it will sell like A and B" into a forecast; this module
helps a person SAY it. It ranks the existing products by how much they resemble
the new one and returns the best few with a score and the reasons. It never
decides anything: the person looks at the list and picks.

Two kinds of evidence, each used only when the data exists:

* attributes - category, brand, supplier, unit of measure, price band and the
  words of the name. Every attribute the new product HAS is worth its weight;
  a candidate that lacks it or differs earns nothing for it. Attributes the new
  product does not have are not counted at all, so a sparse catalogue is not
  punished for what it never recorded.
* early sales - once the new product has ``MIN_EARLY_PERIODS`` periods of sales,
  its first periods are compared with the same number of periods since every
  candidate's own first sale: level (how much) and shape (how it moves). Only a
  candidate with that many periods of history can be compared.

With neither attributes nor enough sales there is nothing to rank by and the
result is empty with ``reason = "not_enough_data"`` - a list is never invented.

Pure Python: no pandas, no numpy, no I/O.
"""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Optional, Sequence

MAX_SUGGESTIONS = 5
MIN_EARLY_PERIODS = 3
# Periods of the early profile that are compared at most (a launch curve older
# than this says little about what the product is).
MAX_EARLY_PERIODS = 12
# A candidate below this score is noise, not a suggestion.
MIN_SCORE = 0.15
# Share of the score that early sales carry when both kinds of evidence exist.
SALES_WEIGHT = 0.4

# What each attribute is worth when it matches (they are renormalised over the
# attributes the new product actually has).
ATTRIBUTE_WEIGHTS = {
    "category": 0.30,
    "brand": 0.15,
    "supplier": 0.10,
    "unit_of_measure": 0.10,
    "price": 0.15,
    "name": 0.20,
}

# Two prices are in the same band when the larger is at most this many times the
# smaller; the similarity falls linearly to zero at PRICE_BAND_FAR.
PRICE_BAND_NEAR = 1.25
PRICE_BAND_FAR = 3.0

_STOPWORDS = frozenset({
    "de", "del", "la", "el", "los", "las", "y", "en", "con", "para", "por", "un", "una",
    "the", "of", "and", "for", "with", "in", "a", "to", "pack", "unidad", "unit",
})
_TOKEN = re.compile(r"[a-z0-9]+")


def _norm(value) -> Optional[str]:
    if value is None:
        return None
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode()
    text = " ".join(text.lower().split())
    return text or None


def name_tokens(name) -> frozenset:
    """The meaningful words of a product name: lower case, accents folded,
    stopwords and one-letter tokens dropped."""
    text = _norm(name)
    if not text:
        return frozenset()
    return frozenset(t for t in _TOKEN.findall(text) if len(t) > 1 and t not in _STOPWORDS)


def _price(value) -> Optional[float]:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) and v > 0 else None


def price_similarity(a, b) -> Optional[float]:
    """1.0 within ``PRICE_BAND_NEAR`` of each other, 0.0 beyond ``PRICE_BAND_FAR``,
    linear in the ratio between; None when either price is missing."""
    pa, pb = _price(a), _price(b)
    if pa is None or pb is None:
        return None
    ratio = max(pa, pb) / min(pa, pb)
    if ratio <= PRICE_BAND_NEAR:
        return 1.0
    if ratio >= PRICE_BAND_FAR:
        return 0.0
    return (PRICE_BAND_FAR - ratio) / (PRICE_BAND_FAR - PRICE_BAND_NEAR)


def _attribute_scores(target: dict, cand: dict) -> tuple[float, float, list[dict]]:
    """(earned, available, reasons) for the attributes the target has."""
    earned = available = 0.0
    reasons: list[dict] = []
    for key in ("category", "brand", "supplier", "unit_of_measure"):
        want = _norm(target.get(key))
        if want is None:
            continue
        available += ATTRIBUTE_WEIGHTS[key]
        if want == _norm(cand.get(key)):
            earned += ATTRIBUTE_WEIGHTS[key]
            reasons.append({"code": f"same_{key}", "params": {"value": str(target.get(key)).strip()}})

    if _price(target.get("price")) is not None:
        available += ATTRIBUTE_WEIGHTS["price"]
        sim = price_similarity(target.get("price"), cand.get("price"))
        if sim:
            earned += ATTRIBUTE_WEIGHTS["price"] * sim
            if sim >= 0.5:
                ratio = max(_price(target["price"]), _price(cand["price"])) / min(
                    _price(target["price"]), _price(cand["price"]))
                reasons.append({"code": "similar_price", "params": {"ratio": round(ratio, 2)}})

    words = name_tokens(target.get("name"))
    if words:
        available += ATTRIBUTE_WEIGHTS["name"]
        other = name_tokens(cand.get("name"))
        shared = words & other
        if shared:
            jaccard = len(shared) / len(words | other)
            earned += ATTRIBUTE_WEIGHTS["name"] * jaccard
            reasons.append({"code": "similar_name", "params": {"words": ", ".join(sorted(shared))}})
    return earned, available, reasons


def _since_first_sale(values: Sequence) -> list[float]:
    """The series from its first positive period on; non-numbers count as zero."""
    out: list[float] = []
    started = False
    for v in values or []:
        try:
            x = float(v)
        except (TypeError, ValueError):
            x = 0.0
        if not math.isfinite(x):
            x = 0.0
        if not started and x > 0:
            started = True
        if started:
            out.append(max(0.0, x))
    return out


def _pearson(a: Sequence[float], b: Sequence[float]) -> Optional[float]:
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    if va <= 0 or vb <= 0:
        return None
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    return cov / math.sqrt(va * vb)


def early_sales_similarity(target: Sequence, cand: Sequence) -> Optional[dict]:
    """How alike the first periods since each product's first sale are.

    ``{"score", "level_ratio", "correlation", "periods"}`` or None when either
    product has fewer than ``MIN_EARLY_PERIODS`` periods since its first sale.
    The score is the level agreement (smaller mean over larger) times a shape
    factor: 0.5 + 0.5 * correlation when both move, 0.75 when one is flat (a
    flat line has no shape to disagree with).
    """
    t, c = _since_first_sale(target), _since_first_sale(cand)
    n = min(len(t), len(c), MAX_EARLY_PERIODS)
    if n < MIN_EARLY_PERIODS:
        return None
    t, c = t[:n], c[:n]
    mt, mc = sum(t) / n, sum(c) / n
    if mt <= 0 or mc <= 0:
        return None
    level = min(mt, mc) / max(mt, mc)
    corr = _pearson(t, c)
    shape = 0.75 if corr is None else 0.5 + 0.5 * max(-1.0, min(1.0, corr))
    return {"score": level * shape, "level_ratio": round(level, 3),
            "correlation": None if corr is None else round(corr, 3), "periods": n}


def suggest_references(target: dict, candidates: Sequence[dict],
                       limit: int = MAX_SUGGESTIONS) -> dict:
    """Rank ``candidates`` as references for ``target``.

    ``target`` and each candidate: ``{"sku", "name", "category", "brand",
    "supplier", "unit_of_measure", "price", "sales"}`` where ``sales`` is the
    per-period units in time order (optional). Returns
    ``{"suggestions": [{"sku", "score", "reasons"}], "basis", "reason"}`` with
    ``basis`` in ``attributes`` / ``early_sales`` / ``attributes+early_sales`` and
    ``reason`` None, or an empty list with ``reason = "not_enough_data"``.
    Scores are 0..1; ties break by SKU so the order is stable.
    """
    limit = max(1, min(int(limit), MAX_SUGGESTIONS))
    own = str(target.get("sku"))
    target_sales = _since_first_sale(target.get("sales") or [])
    use_sales = len(target_sales) >= MIN_EARLY_PERIODS

    ranked = []
    any_attribute = False
    for cand in candidates:
        if str(cand.get("sku")) == own:
            continue
        earned, available, reasons = _attribute_scores(target, cand)
        attr = earned / available if available > 0 else None
        any_attribute = any_attribute or available > 0
        sales = early_sales_similarity(target_sales, cand.get("sales") or []) if use_sales else None
        if sales is not None:
            reasons.append({"code": "similar_early_sales", "params": {
                "level_ratio": sales["level_ratio"], "periods": sales["periods"],
                "correlation": sales["correlation"]}})
        if attr is None and sales is None:
            continue
        if attr is None:
            score = sales["score"]
        elif sales is None:
            # With sales to compare, a candidate that cannot be compared earns
            # nothing for them: it ranks behind one that matches on both.
            score = (1 - SALES_WEIGHT) * attr if use_sales else attr
        else:
            score = (1 - SALES_WEIGHT) * attr + SALES_WEIGHT * sales["score"]
        if score >= MIN_SCORE:
            ranked.append({"sku": str(cand["sku"]), "score": round(score, 4), "reasons": reasons})

    if not any_attribute and not use_sales:
        return {"suggestions": [], "basis": None, "reason": "not_enough_data"}
    ranked.sort(key=lambda r: (-r["score"], r["sku"]))
    basis = ("attributes+early_sales" if any_attribute and use_sales
             else "early_sales" if use_sales else "attributes")
    return {"suggestions": ranked[:limit], "basis": basis,
            "reason": None if ranked else "no_similar_product"}
