"""Manifest of the optional module `pricing`."""
from backend.modules.manifest import ModuleManifest
from backend.modules.pricing.migrations import MIGRATIONS

MANIFEST = ModuleManifest(
    key="pricing",
    route="/precios-y-margenes",
    routers=("backend.modules.pricing.api:router",),
    migrations=tuple(MIGRATIONS),
    order=30,
)
