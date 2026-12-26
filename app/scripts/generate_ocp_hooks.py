"""Generate PyInstaller registrations for OCP's pybind11-exported names."""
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

    dynamic_names: set[str] = {"OCP.OCP"}
    wrapper_sources = sorted(set(package_root.rglob("*.py")) | set(package_root.rglob("*.pyi")))
    for source in wrapper_sources:
        wrapper = _module_name(source.relative_to(package_root))
        if wrapper != "OCP":
            dynamic_names.add("OCP.OCP." + wrapper.removeprefix("OCP."))
        tree = ast.parse(source.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("OCP.OCP"):
                dynamic_names.add(node.module)

    for source in app_root.glob("*.py"):
        tree = ast.parse(source.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("OCP."):
                for imported in node.names:
                    if imported.name != "*":
                        dynamic_names.add(f"{node.module}.{imported.name}")

    # OCP.OCP is a single extension module, so its pre-safe hook must register
    # every runtime-provided namespace before PyInstaller traverses its imports.
    for old in output.glob("hook-OCP*.py"):
        old.unlink()
    lines = ["def pre_safe_import_module(api):"]
    lines.extend(f"    api.add_runtime_module({name!r})" for name in sorted(dynamic_names))
    (output / "hook-OCP.OCP.py").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"OCP package root: {package_root}")
    print(f"Inspected {len(wrapper_sources)} wrapper source/stub files.")
    print(f"Registered {len(dynamic_names)} exact OCP runtime namespaces and exported symbols.")
    return len(dynamic_names)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
