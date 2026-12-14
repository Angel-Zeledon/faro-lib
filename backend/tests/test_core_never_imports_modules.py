"""Core never imports a module: modules contribute through manifests only."""
import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
_IMPORT = re.compile(r"^\s*(?:from|import)\s+backend\.modules\.(\w+)", re.M)
_FRAMEWORK = {"manifest", "loader", "registry", "service", "migrations"}


def _module_keys() -> set[str]:
    return {p.parent.name for p in (BACKEND / "modules").glob("*/manifest.py")}


def test_core_never_imports_modules():
    keys = _module_keys()
    assert {"quality", "procurement", "pricing"} <= keys
    offenders = []
    for path in BACKEND.rglob("*.py"):
        rel = path.relative_to(BACKEND).parts
        if rel[0] in {"modules", "tests", ".venv"}:
            continue
        for m in _IMPORT.finditer(path.read_text(encoding="utf-8")):
            if m.group(1) in keys or m.group(1) not in _FRAMEWORK:
                offenders.append(f"{'/'.join(rel)}: {m.group(0).strip()}")
    assert offenders == []
