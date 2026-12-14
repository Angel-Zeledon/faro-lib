"""
Warehouse management service.

Thin CRUD over the `warehouses` table. Warehouses are also auto-created
implicitly by inventory_stock upserts (see `service._ensure_warehouse`) —
this module exposes the same table for direct listing/creation from the API.
"""

import logging

from backend.db.connection import execute, query, query_one
from backend.inventory.supplier_key import name_key

log = logging.getLogger(__name__)

# Name of the auto-created default warehouse. Every fallback that used to
# hardcode 'principal' (reception, PO lines, sync CSV, per-warehouse status)
# points here so the definition of "default warehouse" has a single owner.
# The DB-side DEFAULT on inventory_stock.warehouse must match (migrations.py).
DEFAULT_WAREHOUSE = "principal"


def name_precedence_key(name: str | None) -> tuple:
    """Sort key for default-warehouse precedence by NAME only:
    DEFAULT_WAREHOUSE first, then case-insensitive alphabetical order.

    Name-based on purpose: hot read paths (service._aggregate_stock_rows_by_sku
    runs once per status request over every stock row) only have stock rows in
    hand, and consulting warehouses.is_default there would add a DB round-trip
    to a pure in-memory aggregation. Paths that already load warehouse rows
    (get_demand_shares) check is_default explicitly BEFORE falling back to
    this key. The casefold matters: a case-sensitive sort lets any Capitalized
    name — 'Tienda Norte' < 'principal' in ASCII — beat lowercase names it
    should follow alphabetically.
    """
    return (name != DEFAULT_WAREHOUSE, (name or "").casefold())


# Zero-width and bidirectional-control code points. They are invisible or
# reorder surrounding text (U+202E flips it right-to-left), so a warehouse
# name carrying them is a display-spoofing vector wherever it renders. Listed
# by code point (not literal) so the source stays reviewable. Stripped at the
# write boundary rather than stored.
_INVISIBLE_CHARS = dict.fromkeys([
    0x200B, 0x200C, 0x200D, 0xFEFF,          # zero-width space / joiners / BOM
    0x202A, 0x202B, 0x202C, 0x202D, 0x202E,  # bidi embeddings / override / pop
    0x2066, 0x2067, 0x2068, 0x2069,          # bidi isolates
])


def _strip_invisible(text: str) -> str:
    return text.translate(_INVISIBLE_CHARS)


def resolve_canonical_name(tenant_id: str, name: str | None) -> str:
    """Normalize a warehouse name at a WRITE boundary (normalize-at-write).

    Strips whitespace and invisible/bidi control characters, and — when the
    tenant already has a warehouse under a different casing — returns THAT
    existing spelling, so 'norte' lands on the existing 'Norte' warehouse/stock
    rows instead of creating a case-variant duplicate (every other query in the
    codebase matches names exactly). An unknown name is returned cleaned and
    becomes the canonical spelling on first use. Empty/missing names fall back
    to DEFAULT_WAREHOUSE, matching upsert_stock's historical default. Read
    paths are NOT normalized.
    """
    stripped = _strip_invisible(name or "").strip()
    if not stripped:
        return DEFAULT_WAREHOUSE
    # Compared through `name_key` (accents, spaces, case, "S.A."), the one
    # normaliser every free-text join uses: 'Sucursal Peña' and 'sucursal pena'
    # are one warehouse. The first spelling in sorted order is the canonical one.
    wanted = name_key(stripped) or None      # a name of only punctuation has no key
    for row in query("SELECT name FROM warehouses WHERE tenant_id = %s ORDER BY name", (tenant_id,)):
        if row["name"] == stripped or (wanted and name_key(row["name"]) == wanted):
            return row["name"]
    return stripped


def list_warehouses(tenant_id: str) -> list[dict]:
    return query(
        "SELECT * FROM warehouses WHERE tenant_id = %s ORDER BY name",
        (tenant_id,),
    )


def count_warehouses(tenant_id: str) -> int:
    row = query_one("SELECT COUNT(*) AS c FROM warehouses WHERE tenant_id = %s", (tenant_id,))
    return row["c"] if row else 0


def list_warehouse_names(tenant_id: str) -> set[str]:
    """Names of warehouses already on file for this tenant — used by every
    stock-write path (PUT /stock, POST /bulk, PO reception) to figure out
    which warehouse names in an incoming payload are actually NEW, so
    max_locations can be enforced against (current count + new names) before
    any row is written."""
    rows = query("SELECT name FROM warehouses WHERE tenant_id = %s", (tenant_id,))
    return {r["name"] for r in rows}


def get_warehouse_by_name(tenant_id: str, name: str):
    return query_one(
        "SELECT * FROM warehouses WHERE tenant_id = %s AND name = %s",
        (tenant_id, name),
    )


LEGAL_ENTITY_MAX = 120


def normalize_entity(value: str | None) -> str | None:
    """Trimmed, or None when blank: an empty box means "no legal entity set"."""
    text = " ".join(str(value or "").split())
    return text or None


def set_legal_entity(tenant_id: str, name: str, entity: str | None) -> dict:
    """
    Name the legal entity a warehouse belongs to, or clear it with None.

    Only transfers between two warehouses that BOTH name an entity, and name
    different ones, wait for an administrator (transfer_service.needs_approval);
    a tenant that never sets one keeps the old send-at-once behaviour.
    """
    entity = normalize_entity(entity)
    if entity is not None and len(entity) > LEGAL_ENTITY_MAX:
        from backend.errors import AppError
        raise AppError("warehouse_legal_entity_too_long",
                       f"A legal entity name is at most {LEGAL_ENTITY_MAX} characters",
                       status_code=422, params={"max": LEGAL_ENTITY_MAX})
    row = query_one(
        "UPDATE warehouses SET legal_entity = %s WHERE tenant_id = %s AND name = %s RETURNING *",
        (entity, tenant_id, name),
    )
    if not row:
        raise ValueError(f"Warehouse '{name}' not found")
    return row


def set_demand_share(tenant_id: str, name: str, share: float | None) -> dict:
    """
    Store the manual demand share (0-100, or None to clear) for one warehouse.
    Used only by tenants whose sales history has no store column — see
    get_demand_shares() for how raw values become the actual split.
    """
    if share is not None and not (0 <= float(share) <= 100):
        raise ValueError("demand_share must be between 0 and 100")
    # Single round-trip: RETURNING doubles as the existence check.
    row = query_one(
        "UPDATE warehouses SET demand_share = %s WHERE tenant_id = %s AND name = %s RETURNING *",
        (share, tenant_id, name),
    )
    if not row:
        raise ValueError(f"Warehouse '{name}' not found")
    return row


def get_default_warehouse_name(tenant_id: str) -> str | None:
    """The tenant's default warehouse, by the ANCHORED flag then by name.

    One place, one answer. `get_demand_shares` resolves it inline below and
    `service._aggregate_stock_rows_by_sku` takes it as an argument, so both the
    "where does demand live" question and the "which row represents this SKU"
    question land on the same warehouse. They did not: the flag is set on the
    tenant's FIRST warehouse, while the name key puts DEFAULT_WAREHOUSE first,
    so a tenant who started with "Bodega Sur" had its demand there and its
    catalog attributes taken from "principal".

    Returns None for a tenant with no warehouse rows at all, which is a caller's
    cue to fall back to the name key alone rather than to invent a name.
    """
    rows = list_warehouses(tenant_id)
    if not rows:
        return None
    default = (
        next((r for r in rows if r.get("is_default")), None)
        or sorted(rows, key=lambda r: name_precedence_key(r["name"]))[0]
    )
    return default["name"]


def get_demand_shares(tenant_id: str) -> dict[str, float]:
    """
    Warehouse name -> demand fraction (sums to 1.0).

    Shares are normalized over the warehouses that have a non-NULL
    demand_share. With none set anywhere, the whole demand belongs to the
    default warehouse (falling back to the alphabetically-first one) — which
    is exactly the pre-multi-warehouse behavior for mono-warehouse tenants.
    """
    rows = list_warehouses(tenant_id)
    if not rows:
        return {}
    set_rows = [r for r in rows if r.get("demand_share") is not None]
    total = sum(float(r["demand_share"]) for r in set_rows)
    if set_rows and total > 0:
        return {r["name"]: float(r["demand_share"]) / total for r in set_rows}
    # Fallback: the ONE resolver — explicit is_default flag, then
    # name_precedence_key (DEFAULT_WAREHOUSE first, then casefolded
    # alphabetical; see its docstring for the 'Tienda Norte' < 'principal'
    # ASCII trap). `_aggregate_stock_rows_by_sku` is handed the same answer, so
    # "which warehouse is the default" really is answered identically now. It
    # was not: this branch checked the flag and that one never did.
    default = get_default_warehouse_name(tenant_id)
    return {default: 1.0} if default else {}


def create_warehouse(tenant_id: str, name: str, is_default: bool = False) -> dict:
    """Idempotent create: if a warehouse with this name already exists for the
    tenant, returns the existing row unchanged rather than 409ing (matches the
    ON CONFLICT ... DO NOTHING pattern already used for auto-created
    warehouses in `service._ensure_warehouse`).

    KNOWN LIMITATION: on a name collision, the requested `is_default` value is
    silently discarded — the existing row's `is_default` wins. No caller flips
    an existing warehouse's default flag yet; if one is added, this function
    needs an explicit UPDATE path for that case."""
    if not (name or "").strip():
        raise ValueError("Warehouse name is required")
    # Normalize-at-write: 'norte' must reuse an existing 'Norte' row, never
    # create a case-variant duplicate location.
    name = resolve_canonical_name(tenant_id, name)
    # The FIRST warehouse a tenant ever gets is their default, whatever the
    # caller asked for. Every tenant used to end up with is_default = false on
    # every row, and "which one is the default" then fell through to
    # name_precedence_key — an answer that MOVES when a warehouse is renamed.
    # Anchoring the flag at creation keeps the default where the tenant put it.
    if not count_warehouses(tenant_id):
        is_default = True
    execute(
        "INSERT INTO warehouses (tenant_id, name, is_default) VALUES (%s, %s, %s) "
        "ON CONFLICT (tenant_id, name) DO NOTHING",
        (tenant_id, name, is_default),
    )
    row = query_one(
        "SELECT * FROM warehouses WHERE tenant_id = %s AND name = %s",
        (tenant_id, name),
    )
    return row  # type: ignore[return-value]


