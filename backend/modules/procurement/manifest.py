"""Manifest of the optional module `procurement`."""
from backend.modules.manifest import ModuleManifest
from backend.modules.procurement.migrations import MIGRATIONS

MANIFEST = ModuleManifest(
    key="procurement",
    route="/compras-estrategicas",
    routers=("backend.modules.procurement.api:router",),
    migrations=tuple(MIGRATIONS),
    order=20,
)
