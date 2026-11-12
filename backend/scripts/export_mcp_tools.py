"""Export the MCP tool catalogue to `Frontend/src/data/mcp-tools.json`.

The developer docs render the MCP tools from that file, so the page and the
server cannot describe two different catalogues:

    backend/.venv/Scripts/python.exe -m backend.scripts.export_mcp_tools
    backend/.venv/Scripts/python.exe -m backend.scripts.export_mcp_tools --check

`--check` regenerates into memory and compares, exiting non-zero on a
difference; `backend/tests/test_mcp_full_surface.py` runs exactly that. A tool
added, renamed or re-described, or an operation added to the public surface
(`operations_reachable`), turns the suite red until the file is regenerated.

Deterministic: catalogue order, no timestamps, no environment values.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = ROOT / "Frontend" / "src" / "data" / "mcp-tools.json"


def build(app=None) -> dict:
    if app is None:
        from backend.main import app as _app
        app = _app
    from backend.api.public_surface import API_PREFIX
    from backend.mcp import catalog, operations, protocol

    tools = []
    for tool in catalog.TOOLS:
        tools.append({
            "name": tool.name,
            "title": tool.title,
            "description": tool.description,
            "group": tool.group,
            "scope": tool.scope,
            "read_only": tool.read_only,
            "destructive": tool.destructive,
            "needs_confirm": tool.needs_confirm,
            "input_schema": tool.input_schema,
            "example_arguments": tool.example_arguments,
            # The public-api.json operation ids this tool runs (empty for the
            # generic tools, which reach all of them).
            "operations": list(tool.operations),
        })
    return {
        "generated_by": "backend/scripts/export_mcp_tools.py",
        "endpoint_path": f"{API_PREFIX}/mcp",
        "protocol_versions": list(protocol.SUPPORTED_VERSIONS),
        "counts": {
            "tools": len(tools),
            "read": sum(1 for t in tools if t["scope"] == "read"),
            "write": sum(1 for t in tools if t["scope"] == "write"),
            "destructive": sum(1 for t in tools if t["destructive"]),
            "operations_reachable": len(operations.catalogue(app)),
        },
        "tools": tools,
    }


def render(app=None) -> str:
    return json.dumps(build(app), indent=1, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="exit 1 if the committed file is stale")
    args = parser.parse_args(argv)
    text = render()
    if args.check:
        current = SNAPSHOT.read_text(encoding="utf-8") if SNAPSHOT.exists() else ""
        if current != text:
            print(f"{SNAPSHOT} is stale: run python -m backend.scripts.export_mcp_tools",
                  file=sys.stderr)
            return 1
        print("mcp-tools.json is up to date")
        return 0
    SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {SNAPSHOT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
