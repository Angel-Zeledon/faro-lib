"""Header resolution against the entity registry (data contract v2, section 1 principle 2).

A file header resolves to a column in two passes: first an exact match on the column's `id` or
canonical Spanish header `es`; then the aliases, column by column in registry order and alias by
alias in listed order, so the first alias that finds a header wins the column (the v1 importers'
rule). Matching is accent-, case- and punctuation-blind. Headers starting with `_` are helper
columns and are ignored silently; any other unmapped header is reported (`contract.column.ignored`,
info). A header that several columns claim through aliases is a question, never a guess
(`contract.column.mapped_twice`, ask). Pure: no I/O.

Alias suggestions for names that differ only by a legal suffix are a *value* concern (supplier,
customer and location names), not a header concern, and belong to the key-matching layer built on
`formats.normalise_key`; this module has no such concept.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Mapping, Optional, Sequence

from forecasting_core.contract.entities import ColumnSpec, EntitySpec, all_entities
from forecasting_core.contract.issues import Issue

V2_DETECTION_THRESHOLD = 0.8

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def normalise_header(header: object) -> str:
    """'Costo Unitario ($)' -> 'costo unitario'; 'item_code' -> 'item code'. Accent-, case- and
    punctuation-blind; the same rule the v1 stock importer applies to headers."""
    if header is None:
        return ""
    text = unicodedata.normalize("NFKD", str(header))
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).lower()
    return _NON_ALNUM.sub(" ", text).strip()


@dataclass(frozen=True)
class HeaderResolution:
    mapping: dict[int, str]
    ignored: list[str] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    missing_required: list[str] = field(default_factory=list)


def _is_helper(header: object) -> bool:
    return str(header if header is not None else "").strip().startswith("_")


def _exact_index(entity: EntitySpec) -> dict[str, str]:
    index: dict[str, str] = {}
    for col in entity.columns:
        index.setdefault(normalise_header(col.id), col.id)
        index.setdefault(normalise_header(col.es), col.id)
    return index


def _alias_index(columns: Sequence[ColumnSpec]) -> dict[str, list[str]]:
    """normalised alias -> ids of the columns that list it, in registry order."""
    index: dict[str, list[str]] = {}
    for col in columns:
        for alias in col.aliases:
            owners = index.setdefault(normalise_header(alias), [])
            if col.id not in owners:
                owners.append(col.id)
    return index


def required_columns(entity: EntitySpec) -> list[str]:
    """Columns that are K (key) for every profile: a file without one cannot be loaded."""
    return [c.id for c in entity.columns if all(level == "K" for level in c.levels.values())]


def resolve_headers(headers: Sequence[str], entity: EntitySpec) -> HeaderResolution:
    mapping: dict[int, str] = {}
    issues: list[Issue] = []
    claimed: set[str] = set()
    pending: list[int] = []
    norms = [normalise_header(h) for h in headers]

    exact = _exact_index(entity)
    for idx, header in enumerate(headers):
        if _is_helper(header) or not norms[idx]:
            continue
        col_id = exact.get(norms[idx])
        if col_id is not None and col_id not in claimed:
            mapping[idx] = col_id
            claimed.add(col_id)
        else:
            pending.append(idx)

    aliases = _alias_index(entity.columns)
    # a header claimed by several still-free columns is a question
    contested: set[int] = set()
    for idx in pending:
        owners = [c for c in aliases.get(norms[idx], []) if c not in claimed]
        if len(owners) > 1:
            contested.add(idx)
            issues.append(Issue("contract.column.mapped_twice", "ask",
                                {"header": str(headers[idx]), "columns": owners}, column=str(headers[idx])))

    unmapped = [i for i in pending if i not in contested]
    for col in entity.columns:
        if col.id in claimed:
            continue
        for alias in col.aliases:
            target = normalise_header(alias)
            hit = next((i for i in unmapped if norms[i] == target), None)
            if hit is not None:
                mapping[hit] = col.id
                claimed.add(col.id)
                unmapped.remove(hit)
                break

    ignored: list[str] = []
    for idx in unmapped:
        ignored.append(str(headers[idx]))
        issues.append(Issue("contract.column.ignored", "info", {"column": str(headers[idx])},
                            column=str(headers[idx])))

    missing = [c for c in required_columns(entity) if c not in claimed]
    return HeaderResolution(mapping=dict(sorted(mapping.items())), ignored=ignored, issues=issues,
                            missing_required=missing)


def detect_entity(headers: Sequence[str]) -> tuple[Optional[str], float]:
    """The entity whose exact `id`/`es` headers cover the most of the file: (entity id, share of the
    file's headers that are exact matches). `(None, 0.0)` when nothing matches. Helper (`_`) and
    blank headers do not count. Ties go to the entity with more matched columns, then the lower
    entity number. A file is v2 when the share is at least `V2_DETECTION_THRESHOLD`."""
    names = {normalise_header(h) for h in headers if not _is_helper(h) and normalise_header(h)}
    if not names:
        return None, 0.0
    best: Optional[tuple[float, int, int, str]] = None
    for entity in all_entities().values():
        exact = _exact_index(entity)
        matched = {col for n, col in exact.items() if n in names}
        hits = sum(1 for n in names if n in exact)
        if not hits:
            continue
        key = (hits / len(names), len(matched), -entity.number, entity.id)
        if best is None or key[:3] > best[:3]:
            best = key
    if best is None:
        return None, 0.0
    return best[3], best[0]


def resolve_enum(column: ColumnSpec, raw: object) -> Optional[str]:
    """The enum value a cell means (its id, or a Spanish spelling from `enum_aliases`), or None
    when it is not one of the allowed values."""
    key = normalise_header(raw)
    if not key:
        return None
    for value in column.enum:
        if normalise_header(value) == key:
            return value
    return column.enum_aliases.get(key) or next(
        (v for a, v in column.enum_aliases.items() if normalise_header(a) == key), None)


def v1_alias_table(entity_id: str, fields: Mapping[str, str]) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """The ordered `(field, aliases)` table a v1 importer matches headers with, derived from the
    registry: `fields` maps each v1 field name to the contract column that carries it, in the
    importer's field order. The aliases are the column's contract id, its Spanish header and its
    registry aliases, normalised, de-duplicated, in that order."""
    from forecasting_core.contract.entities import get_entity
    entity = get_entity(entity_id)
    table = []
    for v1_field, column_id in fields.items():
        col = entity.column(column_id)
        seen: dict[str, None] = {}
        for raw in (*col.aliases, col.id, col.es):
            seen.setdefault(normalise_header(raw), None)
        table.append((v1_field, tuple(seen)))
    return tuple(table)
