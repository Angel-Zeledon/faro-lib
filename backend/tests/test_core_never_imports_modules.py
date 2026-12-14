"""Core never imports a module: modules contribute through manifests only."""
import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
_FRAMEWORK = {"manifest", "loader", "registry", "service", "migrations"}
_ABS = re.compile(r"^\s*(?:from|import)\s+backend\.modules\.(\w+)", re.M)
_FROM_PKG = re.compile(r"^\s*from\s+backend\.modules\s+import\s+([^\n#]+)", re.M)
_RELATIVE = re.compile(r"^\s*from\s+\.+\s*modules(?:\.(\w+))?", re.M)
_REL_PKG = re.compile(r"^\s*from\s+\.+\s+import\s+([^\n#]+)", re.M)
_DYNAMIC = re.compile(r"""import_module\(\s*f?["']backend\.modules\.(\w*)""")


def _module_keys() -> set[str]:
    return {p.parent.name for p in (BACKEND / "modules").glob("*/manifest.py")}


def _uses(text: str, keys: set[str]) -> list[str]:
    hits = []
    for m in _ABS.finditer(text):
        if m.group(1) in keys or m.group(1) not in _FRAMEWORK:
            hits.append(m.group(0).strip())
    for m in _FROM_PKG.finditer(text):
        names = {n.strip().split(" as ")[0].strip("() ") for n in m.group(1).split(",")}
        if names & keys or names - _FRAMEWORK - {""}:
            hits.append(m.group(0).strip())
    for m in _RELATIVE.finditer(text):
        if m.group(1) is None or m.group(1) in keys or m.group(1) not in _FRAMEWORK:
            hits.append(m.group(0).strip())
    for m in _REL_PKG.finditer(text):
        if "modules" in {n.strip() for n in m.group(1).split(",")}:
            hits.append(m.group(0).strip())
    for m in _DYNAMIC.finditer(text):
        if m.group(1) in keys or m.group(1) not in _FRAMEWORK:
            hits.append(m.group(0).strip())
    return hits


def test_core_never_imports_modules():
    keys = _module_keys()
    assert {"quality", "procurement", "pricing"} <= keys
    offenders = []
    for path in BACKEND.rglob("*.py"):
        rel = path.relative_to(BACKEND).parts
        if rel[0] in {"modules", "tests", ".venv"}:
            continue
        offenders += [f"{'/'.join(rel)}: {h}" for h in _uses(path.read_text(encoding="utf-8"), keys)]
    assert offenders == []


def test_the_scanner_catches_every_import_form():
    keys = {"quality"}
    for line in ("from backend.modules.quality import service",
                 "import backend.modules.quality.api",
                 "from backend.modules import quality",
                 "from backend.modules import service, quality",
                 "from ..modules.quality import service",
                 "from . import modules",
                 "importlib.import_module(\"backend.modules.quality.api\")",
                 "importlib.import_module(f\"backend.modules.{key}.manifest\")"):
        assert _uses(line, keys), line
    for line in ("from backend.modules import service", "from backend.modules.loader import load_manifests"):
        assert _uses(line, keys) == [], line
