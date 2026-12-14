"""Discovers module manifests: every `backend/modules/<key>/manifest.py` with a `MANIFEST`."""
from __future__ import annotations

import importlib
import pkgutil
from functools import lru_cache

import backend.modules as _pkg
from backend.modules.manifest import ModuleManifest


def resolve(ref: str):
    """`"package.module:attribute"` -> the object."""
    mod, _, attr = ref.partition(":")
    return getattr(importlib.import_module(mod), attr)


@lru_cache(maxsize=1)
def _discover() -> tuple[ModuleManifest, ...]:
    found: list[ModuleManifest] = []
    for info in pkgutil.iter_modules(_pkg.__path__):
        if not info.ispkg:
            continue
        try:
            mod = importlib.import_module(f"{_pkg.__name__}.{info.name}.manifest")
        except ModuleNotFoundError as exc:
            if exc.name == f"{_pkg.__name__}.{info.name}.manifest":
                continue
            raise
        found.append(mod.MANIFEST)
    found.sort(key=lambda m: (m.order, m.key))
    keys = [m.key for m in found]
    if len(keys) != len(set(keys)):
        raise RuntimeError(f"duplicate module keys: {keys}")
    return tuple(found)


def load_manifests() -> tuple[ModuleManifest, ...]:
    return _discover()


def register_sources() -> None:
    """Register every manifest's demand/supply sources with the planning registry (idempotent)."""
    from backend.planning import registry
    have_d = {s.key for _, s in registry._DEMAND}
    have_s = {s.key for _, s in registry._SUPPLY}
    for m in load_manifests():
        for src in m.demand_sources:
            if src.key not in have_d:
                registry.register_demand_source(src, module_key=m.key)
        for src in m.supply_sources:
            if src.key not in have_s:
                registry.register_supply_source(src, module_key=m.key)
