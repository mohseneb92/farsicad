"""Generate PyInstaller aliases for the OCP namespaces used by FarsiCAD."""
from __future__ import annotations

import ast
from pathlib import Path


def main() -> int:
    app_root = Path(__file__).resolve().parents[1] / "farsicad"
    output = Path(__file__).resolve().parents[1] / "pyinstaller_hooks" / "pre_safe_import_module"
    output.mkdir(parents=True, exist_ok=True)

    aliases: set[str] = {"OCP.OCP"}
    for source in app_root.rglob("*.py"):
        tree = ast.parse(source.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom) or not node.module or not node.module.startswith("OCP."):
                continue
            aliases.add("OCP.OCP." + node.module.removeprefix("OCP."))
            for imported in node.names:
                if imported.name != "*":
                    aliases.add(f"{node.module}.{imported.name}")

    for old in output.glob("hook-OCP*.py"):
        old.unlink()
    lines = ["def pre_safe_import_module(api):"]
    lines.extend(f"    api.add_alias_module('OCP.OCP', {name!r})" for name in sorted(aliases) if name != "OCP.OCP")
    (output / "hook-OCP.OCP.py").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Registered {len(aliases) - 1} FarsiCAD-required OCP namespaces and symbols.")
    return len(aliases)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
