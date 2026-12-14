"""Registry of demand and supply sources.

A source registered with `module_key` is returned only for a tenant that has
that module switched on; a source with no `module_key` (a core source) always is.
"""
from __future__ import annotations

from backend.planning.protocols import DemandSource, SupplySource

# (module_key | None, source), in registration order.
_DEMAND: list[tuple[str | None, DemandSource]] = []
_SUPPLY: list[tuple[str | None, SupplySource]] = []


def _register(store: list, src, module_key: str | None) -> None:
    if any(s.key == src.key for _, s in store):
        raise ValueError(f"source {src.key!r} is already registered")
    store.append((module_key, src))


def register_demand_source(src: DemandSource, *, module_key: str | None = None) -> None:
    _register(_DEMAND, src, module_key)


def register_supply_source(src: SupplySource, *, module_key: str | None = None) -> None:
    _register(_SUPPLY, src, module_key)


_manifest_sources_loaded = False


def _ensure_manifest_sources() -> None:
    global _manifest_sources_loaded
    if not _manifest_sources_loaded:
        _manifest_sources_loaded = True
        from backend.modules import loader  # discovery, not a module
        loader.register_sources()


def _for(store: list, tenant_id: str) -> list:
    _ensure_manifest_sources()
    if not any(k for k, _ in store):
        return [s for _, s in store]
    from backend.modules import service  # the module framework, not a module
    on = service.enabled_keys(tenant_id)
    return [s for k, s in store if k is None or k in on]


def demand_sources_for(tenant_id: str) -> list[DemandSource]:
    return _for(_DEMAND, tenant_id)


def supply_sources_for(tenant_id: str) -> list[SupplySource]:
    return _for(_SUPPLY, tenant_id)
