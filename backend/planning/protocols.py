"""Core Protocols a module (or a core source) implements to contribute demand or supply.

Core defines the contract; a module registers an implementation through its
manifest (`backend/modules/manifest.py`) and core never imports the module.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Iterable, Protocol, runtime_checkable


@dataclass
class PlanningContext:
    today: date
    skus: frozenset[str] | None
    locations: frozenset[str] | None
    period: str


@dataclass
class DemandLine:
    sku: str
    location: str
    qty_per_day: float
    date_from: date
    date_to: date
    source_key: str
    provenance: dict = field(default_factory=dict)


@dataclass
class SupplyLine:
    sku: str
    location: str
    qty: float
    expected_date: date | None
    source_key: str
    provenance: dict = field(default_factory=dict)


@runtime_checkable
class DemandSource(Protocol):
    key: str
    covers_flows: frozenset[str]

    def demand(self, tenant_id: str, ctx: PlanningContext) -> Iterable[DemandLine]: ...


@runtime_checkable
class SupplySource(Protocol):
    key: str

    def supply(self, tenant_id: str, ctx: PlanningContext) -> Iterable[SupplyLine]: ...
