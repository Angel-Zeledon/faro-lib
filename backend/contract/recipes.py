"""Load recipes: how one source's file maps onto one entity, as numbered revisions.

A recipe is never edited. Every change is a new revision, so a load can always say which
revision it ran with and a recurring feed re-applies exactly what was agreed (contract spec 4.6).
"""
from __future__ import annotations

import hashlib
from typing import Optional, Sequence

import psycopg2.errors
from forecasting_core.contract.aliases import normalise_header

from backend.db.connection import _json, query_one
from backend.utils.ids import generate_id

_PARTS = ("mapping", "transforms", "answers", "filters", "options")


def header_signature(headers: Sequence[str], sheet: str | None) -> str:
    """sha1 of the normalised headers (in order) and the sheet name: two files with the same
    signature were exported by the same report."""
    text = "\x1f".join(normalise_header(h) for h in headers) + "\x1e" + normalise_header(sheet or "")
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def current_recipe(tenant_id: str, source_id: str, entity: str) -> Optional[dict]:
    """The highest revision of the (source, entity) recipe, or None."""
    return query_one(
        """SELECT * FROM load_recipes
           WHERE tenant_id = %s AND source_id = %s AND entity = %s
           ORDER BY revision DESC LIMIT 1""",
        (tenant_id, source_id, entity),
    )


def get_recipe(tenant_id: str, recipe_id: str) -> Optional[dict]:
    return query_one("SELECT * FROM load_recipes WHERE tenant_id = %s AND id = %s", (tenant_id, recipe_id))


def save_revision(tenant_id: str, source_id: str, entity: str, user_id: Optional[str], **parts) -> dict:
    """Store the next revision. `parts` are the recipe columns (`mapping`, `transforms`, `answers`,
    `filters`, `options`, `header_signature`); a part not given starts empty."""
    unknown = set(parts) - set(_PARTS) - {"header_signature"}
    if unknown:
        raise TypeError(f"unknown recipe parts: {sorted(unknown)}")
    values = [_json(parts.get(p) or {}) for p in _PARTS]
    for attempt in (1, 2):
        try:
            return query_one(
                """INSERT INTO load_recipes
                     (id, tenant_id, source_id, entity, revision,
                      mapping, transforms, answers, filters, options, header_signature, created_by)
                   SELECT %s, %s, %s, %s, COALESCE(MAX(revision), 0) + 1,
                          %s, %s, %s, %s, %s, %s, %s
                   FROM load_recipes WHERE tenant_id = %s AND source_id = %s AND entity = %s
                   RETURNING *""",
                (generate_id("rcp"), tenant_id, source_id, entity, *values,
                 parts.get("header_signature"), user_id, tenant_id, source_id, entity),
            )
        except psycopg2.errors.UniqueViolation:
            # Two saves raced for the same revision number: the loser takes the next one.
            if attempt == 2:
                raise
    raise AssertionError("unreachable")
