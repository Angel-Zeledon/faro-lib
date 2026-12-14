"""What a module declares to the core. A module is one folder with a `manifest.py`
exposing `MANIFEST`; core discovers it (`loader.py`) and never imports it by name.

Deliberate amendment of the Task 45 interface: one extra defaulted field,
`order`. Modules are sorted by `(order, key)`, so migration order, the module
list and router mounting are deterministic and stay as they were before
manifests (quality 10, procurement 20, pricing 30); equal `order` falls back to
the key. A new module needs no `order` unless its migrations depend on another's.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ModuleManifest:
    key: str
    route: str
    # "package.module:attribute" references to APIRouter objects, resolved when
    # the app mounts them (keeps the manifest import light).
    routers: tuple[str, ...] = ()
    migrations: tuple[tuple[str, str], ...] = ()
    status_input_tables: tuple[str, ...] = ()
    demand_sources: tuple[Any, ...] = ()
    supply_sources: tuple[Any, ...] = ()
    contract_entities: tuple[str, ...] = ()
    # Position among modules (migration order, menu order); ties by key.
    order: int = 100
