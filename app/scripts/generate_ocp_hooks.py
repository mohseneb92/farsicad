"""Generate PyInstaller aliases for OCP's single pybind11 extension."""
from __future__ import annotations

import ast
from pathlib import Path

import OCP


def _module_name(relative: Path) -> str:
    parts = list(relative.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    return "OCP" + ("." + ".".join(parts) if parts else "")


def main() -> int:
    package_root = Path(OCP.__file__).resolve().parent
    app_root = Path(__file__).resolve().parents[1] / "farsicad"
    output = Path(__file__).resolve().parents[1] / "pyinstaller_hooks" / "pre_safe_import_module"
    output.mkdir(parents=True, exist_ok=True)

    aliases: set[str] = {"OCP.OCP"}
    wrapper_sources = sorted(set(package_root.rglob("*.py")) | set(package_root.rglob("*.pyi")))
    for source in wrapper_sources:
        wrapper = _module_name(source.relative_to(package_root))
        if wrapper != "OCP":
            aliases.add("OCP.OCP." + wrapper.removeprefix("OCP."))
        tree = ast.parse(source.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("OCP.OCP"):
                aliases.add(node.module)

    for source in app_root.glob("*.py"):
        tree = ast.parse(source.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("OCP."):
                for imported in node.names:
                    if imported.name != "*":
                        aliases.add(f"{node.module}.{imported.name}")

    for old in output.glob("hook-OCP*.py"):
        old.unlink()
    lines = ["def pre_safe_import_module(api):"]
    lines.extend(f"    api.add_alias_module('OCP.OCP', {name!r})" for name in sorted(aliases) if name != "OCP.OCP")
    (output / "hook-OCP.OCP.py").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"OCP package root: {package_root}")
    print(f"Inspected {len(wrapper_sources)} wrapper source/stub files.")
    print(f"Mapped {len(aliases) - 1} dynamic namespaces and exported symbols to the native extension.")
    return len(aliases)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
