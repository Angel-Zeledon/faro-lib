"""What a module declares to the core. A module is one folder with a `manifest.py`
exposing `MANIFEST`; core discovers it (`loader.py`) and never imports it by name.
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
