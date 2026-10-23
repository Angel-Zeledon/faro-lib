"""A stock FILE as a sync source: analyse it, make the profile it implies, and
apply it through the same pipeline as a pulled or pushed source.

`tablefile` turns bytes into a table. This module decides what the table MEANS
and whether a later file is still the same kind of file, and it is the only
place that does:

* `analyze`        which column is the SKU, the quantity, the warehouse...; the
                   file's decimal convention; what in it a person must look at.
* `profile_body`   the push profile that analysis implies, with the safe defaults
                   (nothing is ever zeroed because a SKU is absent from a file).
* `check_against`  does a LATER file still fit that profile? A renamed column, a
                   switch from "1.234,5" to "1,234.5", mojibake in the SKUs, a
                   truncated export: any of these holds the file for a person
                   instead of becoming stock.
* `apply`          the rows through `ingest`, as one full snapshot (or a partial
                   batch for a file that carries only what changed).

The brake, the mapping, idempotency and the run log are the sync engine's, not
reimplemented here: there is one validation path for stock, whatever its
transport. Pure except `apply`.
"""

from __future__ import annotations

import re
from typing import Any, Optional

from backend.errors import AppError
from backend.inventory_sync import fields as F
from backend.inventory_sync import suggest
from backend.inventory_sync.tablefile import Table
from backend.inventory_sync.tablefile import _is_number_like as tablefile_is_number_like
from backend.utils import stock_import

PART_ROWS = 5000
SAMPLE_VALUES = 40
DASHES = ("-", "--", "—", "–")
_SCIENTIFIC = re.compile(r"^\d(?:[.,]\d+)?[eE][+-]?\d{1,3}$")
# What share of a file's rows may be unreadable (extra cells, broken lines)
# before the file is held for a person instead of applied with those rows lost.
MAX_UNREADABLE_PCT = 2.0


# ── Analysis ─────────────────────────────────────────────────────────────────

def _samples(table: Table, column: str) -> list[Any]:
    out: list[Any] = []
    for r in table.rows:
        v = r.get(column)
        if v is not None:
            out.append(v)
            if len(out) >= SAMPLE_VALUES:
                break
    return out


def _is_num(v: Any) -> bool:
    """A cell that IS a number. Deliberately stricter than the importer's
    `parse_number`, which drops words to read "12,50 USD" and so reads
    "Producto 1" as 1: fine for a column already known to be a quantity, wrong
    for deciding which column is one."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return True
    return tablefile_is_number_like(v) and stock_import.parse_number(v) is not None


def _guess_by_content(table: Table, mapping: dict[str, dict]) -> None:
    """A file whose headers say nothing ("col_1", "Unnamed: 0", a language the
    vocabulary lacks): the SKU is the column of unique codes, the quantity a
    column of non-negative numbers. Low confidence, and the person confirms."""
    taken = {m["column"] for m in mapping.values()}
    n = len(table.rows)
    if n < 3:
        return
    if "sku" not in mapping:
        best, best_score = None, 0.0
        for c in table.columns:
            if c in taken:
                continue
            vals = [str(v) for v in _samples(table, c)]
            if len(vals) < min(n, 3):
                continue
            allv = [str(r.get(c)) for r in table.rows if r.get(c) is not None]
            unique = len(set(allv)) / max(1, len(allv))
            numeric_share = sum(1 for v in vals if _is_num(v)) / len(vals)
            avg_len = sum(len(v) for v in vals) / len(vals)
            if unique >= 0.97 and 1 <= avg_len <= 40:
                # Codes that are not plain numbers are the likelier SKUs; a
                # column of unique numbers still qualifies (numeric item codes).
                # A code has no spaces; a description nearly always does.
                no_space = sum(1 for v in vals if " " not in v) / len(vals)
                score = unique + (0.1 if numeric_share < 0.5 else -0.1) + 0.3 * no_space - avg_len / 1000
                if score > best_score:
                    best, best_score = c, score
        if best:
            mapping["sku"] = {"column": best, "confidence": 0.4, "label": "low", "reasons": ["content_unique_codes"]}
            taken.add(best)
    if "current_stock" not in mapping:
        best, best_score = None, 0.0
        for c in table.columns:
            if c in taken:
                continue
            vals = _samples(table, c)
            if len(vals) < min(n, 3) or not all(_is_num(v) for v in vals):
                continue
            nums = [stock_import.parse_number(v) for v in vals]
            if any(x is None or x < 0 for x in nums):
                continue
            fractional = sum(1 for x in nums if x != int(x))
            score = 1.0 - fractional / len(nums) * 0.5
            if score > best_score:
                best, best_score = c, score
        if best:
            mapping["current_stock"] = {"column": best, "confidence": 0.35, "label": "low",
                                        "reasons": ["content_numbers"]}


def analyze(table: Table, *, mapping_override: Optional[dict] = None) -> dict:
    """What a table of stock probably is, and what a person has to look at."""
    cols = [{"name": c, "samples": _samples(table, c)} for c in table.columns]
    sugg = suggest.suggest_mapping(cols)
    mapping: dict[str, dict] = dict(sugg["mapping"])
    _guess_by_content(table, mapping)
    if mapping_override:
        for field, column in mapping_override.items():
            if field not in F.CANONICAL_FIELDS:
                continue
            if column in (None, ""):
                mapping.pop(field, None)
                continue
            if column not in table.columns:
                raise AppError("inventory_sync_mapping_invalid", "The column is not in the file.",
                               status_code=422, params={"reason": "unknown_column", "field": field,
                                                        "column": str(column)[:60]})
            for other, m in list(mapping.items()):
                if m["column"] == column and other != field:
                    mapping.pop(other)
            mapping[field] = {"column": column, "confidence": 1.0, "label": "high", "reasons": ["chosen_by_person"]}
    issues: list[dict] = []
    missing = [f for f in F.REQUIRED_FIELDS if f not in mapping]
    if missing:
        issues.append({"code": "missing_required", "severity": "blocker", "params": {"fields": ", ".join(missing)}})
    for f, m in mapping.items():
        if f in F.REQUIRED_FIELDS and m["label"] == "low":
            issues.append({"code": "low_confidence", "severity": "confirm",
                           "params": {"field": f, "column": m["column"]}})

    # The decimal convention is a property of the FILE, decided once on every
    # numeric cell and never per cell: "1.250" is 1250 or 1.25 depending on it.
    numeric_cols = [mapping[f]["column"] for f in F.NUMBER_FIELDS if f in mapping]
    text_cells = [str(r.get(c)) for r in table.rows for c in numeric_cols
                  if isinstance(r.get(c), str) and r.get(c) not in DASHES]
    decimal = "dot"
    # Whether the file PROVES its convention (a cell like "12,5" or "12.5"), as
    # opposed to merely containing integers: only proof can contradict a stored
    # convention, so a file of whole numbers never trips the check.
    evidence = False
    ambiguous: list[str] = []
    if text_cells:
        if stock_import.has_decimal_comma(text_cells):
            decimal, evidence = "comma", True
        else:
            ambiguous = stock_import.dot_is_ambiguous(text_cells)
            if ambiguous:
                decimal = "ambiguous"
                issues.append({"code": "decimal_ambiguous", "severity": "confirm",
                               "params": {"examples": ", ".join(ambiguous[:3])}})
            else:
                evidence = any(re.search(r"\d\.\d{1,2}(?!\d)", c) for c in text_cells)

    dash = False
    stock_col = mapping.get("current_stock", {}).get("column")
    if stock_col:
        vals = [r.get(stock_col) for r in table.rows]
        dash = any(isinstance(v, str) and v in DASHES for v in vals)
        if dash:
            issues.append({"code": "dash_as_zero", "severity": "confirm", "params": {}})

    sku_col = mapping.get("sku", {}).get("column")
    wh_col = mapping.get("warehouse", {}).get("column")
    scientific = blank_sku = duplicates = 0
    seen: set = set()
    warehouses: dict[str, int] = {}
    negatives = 0
    for r in table.rows:
        sku = r.get(sku_col) if sku_col else None
        if sku is None or str(sku).strip() == "":
            blank_sku += 1
        elif isinstance(sku, str) and _SCIENTIFIC.match(sku):
            scientific += 1
        wh = r.get(wh_col) if wh_col else None
        if wh_col and wh is not None:
            warehouses[str(wh)] = warehouses.get(str(wh), 0) + 1
        key = (str(sku).casefold(), str(wh).casefold() if wh is not None else "")
        if sku is not None:
            if key in seen:
                duplicates += 1
            seen.add(key)
        if stock_col:
            v = r.get(stock_col)
            n = v if isinstance(v, (int, float)) else (stock_import.parse_number(v) if v is not None else None)
            if n is not None and n < 0:
                negatives += 1
    if scientific:
        issues.append({"code": "sku_scientific", "severity": "hold", "params": {"count": scientific}})
    if duplicates:
        issues.append({"code": "duplicate_keys", "severity": "warning", "params": {"count": duplicates}})
    if blank_sku:
        issues.append({"code": "blank_sku", "severity": "warning", "params": {"count": blank_sku}})
    if negatives:
        issues.append({"code": "negative_stock", "severity": "warning", "params": {"count": negatives}})
    skipped = table.meta.get("skipped") or {}
    unreadable = int(skipped.get("ragged", 0))
    total = len(table.rows) + unreadable
    pct = (unreadable / total * 100) if total else 0.0
    if unreadable:
        issues.append({"code": "unreadable_rows", "severity": "hold" if pct > MAX_UNREADABLE_PCT else "warning",
                       "params": {"count": unreadable, "pct": round(pct, 1)}})

    preview = []
    for r in table.rows[:5]:
        preview.append({f: r.get(m["column"]) for f, m in mapping.items()})
    return {
        "format": table.meta.get("format"), "encoding": table.meta.get("encoding"),
        "delimiter": table.meta.get("delimiter"), "sheet": table.meta.get("sheet"),
        "header_line": table.meta.get("header_line"), "preamble_lines": table.meta.get("preamble_lines", 0),
        "headerless": bool(table.meta.get("headerless")), "container": table.meta.get("container"),
        "skipped": {k: skipped.get(k, 0) for k in ("blank", "footer", "repeated_header", "ragged")},
        "skipped_samples": (skipped.get("samples") or [])[:5],
        "columns": table.columns[:60], "rows": len(table.rows),
        "mapping": mapping, "missing_required": missing,
        "decimal": decimal, "decimal_evidence": evidence, "dash_as_zero": dash,
        "warehouses": sorted(warehouses)[:50], "warehouse_count": len(warehouses),
        "duplicates": duplicates, "negatives": negatives, "preview": preview,
        "issues": issues,
    }


def public(analysis: dict) -> dict:
    """The analysis as stored on a held file and shown on the screen."""
    return analysis


# ── The profile a file implies ───────────────────────────────────────────────

def profile_body(analysis: dict, *, name: str, decimal: Optional[str] = None, fresh_tenant: bool = False,
                 default_warehouse: Optional[str] = None, treat_dash_as_zero: Optional[bool] = None) -> dict:
    """The body for `profiles.create`. Defaults are the safe ones: a SKU absent
    from a file is NEVER zeroed (`ignore`), negative stock and duplicate keys
    are rejected rows (visible), and the engine's brake stays on."""
    dec = decimal or analysis.get("decimal") or "dot"
    if dec == "ambiguous":
        raise AppError("inventory_sync_mapping_invalid", "Say whether the dot is a decimal or a thousands separator.",
                       status_code=422, params={"reason": "decimal_unanswered"})
    mapping: dict[str, dict] = {}
    for field, m in analysis["mapping"].items():
        spec: dict[str, Any] = {"column": m["column"]}
        if field in F.NUMBER_FIELDS or field in F.INTEGER_FIELDS:
            spec["decimal"] = dec
        mapping[field] = spec
    dash = analysis.get("dash_as_zero") if treat_dash_as_zero is None else treat_dash_as_zero
    if dash and "current_stock" in mapping:
        mapping["current_stock"]["value_map"] = {d: "0" for d in DASHES}
    return {
        "name": name, "source_kind": "push", "stock_model": "snapshot", "mapping": mapping,
        "missing_policy": "ignore", "negative_policy": "reject", "duplicate_policy": "reject",
        # The first file into an empty catalogue creates its warehouses; once
        # there is stock, a new warehouse name is far more likely a typo.
        "allow_new_warehouses": bool(fresh_tenant),
        "default_warehouse": default_warehouse,
    }


# ── Does a later file still fit? ─────────────────────────────────────────────

def _find_column(table: Table, wanted: str) -> Optional[str]:
    if wanted in table.columns:
        return wanted
    key = suggest.compact(wanted)
    for c in table.columns:
        if suggest.compact(c) == key:
            return c
    return None


def align(profile: dict, table: Table) -> tuple[list[dict], list[str], dict]:
    """(rows keyed by the PROFILE's column names, the profile columns the file
    lacks, {profile column: file column} for the ones renamed by case/accent).
    A file reordering or re-casing its headers is the same file."""
    wanted = {spec["column"] for spec in (profile.get("mapping") or {}).values() if spec.get("column")}
    wanted |= {f["column"] for f in (profile.get("filters") or []) if f.get("column")}
    lookup: dict[str, Optional[str]] = {w: _find_column(table, w) for w in wanted}
    missing = sorted(w for w, c in lookup.items() if c is None)
    renamed = {w: c for w, c in lookup.items() if c is not None and c != w}
    rows = [{w: r.get(c) for w, c in lookup.items() if c is not None} for r in table.rows]
    return rows, missing, renamed


def check_against(profile: dict, table: Table, analysis: dict) -> Optional[dict]:
    """None when the file fits the profile; otherwise the FIRST reason it must
    be held for a person, as {code, params}."""
    _, missing, _ = align(profile, table)
    if missing:
        return {"code": "file_drop_stock_columns_changed", "params": {"missing": ", ".join(missing)[:200]}}
    stored = {spec.get("decimal") for f, spec in (profile.get("mapping") or {}).items()
              if f in F.NUMBER_FIELDS and spec.get("decimal") in ("dot", "comma")}
    now = analysis.get("decimal")
    if stored and now in ("dot", "comma") and analysis.get("decimal_evidence"):
        was = next(iter(stored))
        if was != now:
            return {"code": "file_drop_stock_decimal_changed", "params": {"was": was, "now": now}}
    for issue in analysis.get("issues", []):
        if issue["severity"] == "hold":
            return {"code": f"file_drop_stock_{issue['code']}", "params": issue["params"]}
    return None


# ── Applying ─────────────────────────────────────────────────────────────────

def apply(tenant_id: str, user_id: str, profile: dict, table: Table, batch_key: str, *,
          partial: bool = False, override_brake: bool = False, attempt: str = "") -> dict:
    """The file's rows through `ingest`. A full snapshot by default (so the
    brake can see vanished SKUs and a collapsed row count); `partial` for a file
    that carries only the SKUs that changed. Returns the run's public summary."""
    from backend.inventory_sync import ingest

    rows, missing, _ = align(profile, table)
    if missing:
        raise AppError("file_drop_stock_columns_changed", "The file lacks columns the sync maps.",
                       status_code=409, params={"missing": ", ".join(missing)[:200]})
    key = re.sub(r"[^A-Za-z0-9._:-]", "", batch_key)[:60]
    if attempt:
        key = f"{key}:{re.sub(r'[^A-Za-z0-9._:-]', '', attempt)[:30]}"
    if partial:
        out = None
        pieces = [rows[i:i + PART_ROWS] for i in range(0, len(rows), PART_ROWS)] or [[]]
        for n, piece in enumerate(pieces, start=1):
            out = ingest.ingest(tenant_id, user_id, profile["id"], batch_id=f"{key}-p{n}", rows=piece,
                                override_brake=override_brake)
        return (out or {}).get("run") or {}
    pieces = [rows[i:i + PART_ROWS] for i in range(0, len(rows), PART_ROWS)] or [[]]
    out = {}
    for n, piece in enumerate(pieces, start=1):
        out = ingest.ingest(tenant_id, user_id, profile["id"], batch_id=f"{key}-{n}", rows=piece,
                            snapshot_id=key, last=(n == len(pieces)), override_brake=override_brake)
    return out.get("run") or {}
