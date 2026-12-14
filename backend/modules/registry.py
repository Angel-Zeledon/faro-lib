"""The optional modules that exist, derived from their manifests.

A module is added by creating `backend/modules/<key>/manifest.py`; no core code
changes. Two things still live outside the folder: its router tag must be
classified in `backend/api/public_surface.py` (`EXPOSED_TAGS`/`INTERNAL_TAGS`),
and its `modules.<key>.*` i18n keys go into the frontend translations. `key` is stable (stored per company); `route` is
the screen it opens; the title and description are i18n keys the frontend
renders (`modules.<key>.*`).
"""
from __future__ import annotations

from dataclasses import dataclass

from backend.modules.loader import load_manifests


@dataclass(frozen=True)
class Module:
    key: str
    route: str


MODULES: tuple[Module, ...] = tuple(Module(m.key, m.route) for m in load_manifests())

KEYS: frozenset[str] = frozenset(m.key for m in MODULES)
