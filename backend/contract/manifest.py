"""The manifest of a load (contract spec 4.1): what the sender says about the file.

In a ZIP bundle it is `manifest.json`; for a single file it is optional query fields or the
answers given on screen. This module only checks its shape. Everything it names (entity,
mode, scope) is verified against the entity registry by the stager (Task 6), not here.
"""
from __future__ import annotations

import json
from datetime import date
from typing import Any

from forecasting_core.contract.entities import LOAD_MODES

from backend.errors import AppError

CONTRACT_VERSION = "2.0"
_KNOWN_KEYS = frozenset({
    "contract_version", "entity", "mode", "scope", "as_of_date", "options", "source_id", "recipe_id",
})


def _bad(field: str) -> AppError:
    return AppError("contract_manifest_invalid", f"The manifest field '{field}' is not valid.",
                    status_code=422, params={"field": field})


def parse_manifest(raw: str | dict | None) -> dict[str, Any]:
    """A manifest given as JSON text or an object, checked and returned as a plain dict.
    Unknown keys are kept (a later contract version may add some); known ones are validated."""
    if raw is None or raw == "":
        return {}
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raise _bad("manifest") from None
    if not isinstance(raw, dict):
        raise _bad("manifest")
    out = dict(raw)
    version = out.get("contract_version")
    if version is not None and str(version) != CONTRACT_VERSION:
        raise _bad("contract_version")
    for key in ("entity", "mode", "as_of_date", "source_id", "recipe_id"):
        if out.get(key) is not None and not isinstance(out[key], str):
            raise _bad(key)
    if out.get("mode") is not None and out["mode"] not in LOAD_MODES:
        raise _bad("mode")
    for key in ("scope", "options"):
        if out.get(key) is not None and not isinstance(out[key], dict):
            raise _bad(key)
    if out.get("as_of_date") is not None:
        try:
            date.fromisoformat(out["as_of_date"])
        except ValueError:
            raise _bad("as_of_date") from None
    return out


def known_keys() -> frozenset[str]:
    return _KNOWN_KEYS
