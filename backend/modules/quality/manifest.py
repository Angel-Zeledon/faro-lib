"""Manifest of the optional module `quality`."""
from backend.modules.manifest import ModuleManifest
from backend.modules.quality.migrations import MIGRATIONS

MANIFEST = ModuleManifest(
    key="quality",
    route="/calidad-y-merma",
    routers=("backend.modules.quality.api:router",),
    migrations=tuple(MIGRATIONS),
    order=10,
)
