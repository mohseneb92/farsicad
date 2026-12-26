"""Generate PyInstaller pre-safe hooks for OCP's pybind11-exported names."""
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
        relative = source.relative_to(package_root)
        wrapper = _module_name(relative)
        if wrapper != "OCP":
            # Every wrapper namespace is provided by the single native OCP extension.
            dynamic_names.add("OCP.OCP." + wrapper.removeprefix("OCP."))
        try:
            tree = ast.parse(source.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeError) as exc:
            raise RuntimeError(f"Cannot inspect OCP wrapper {source}: {exc}") from exc
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("OCP.OCP"):
                dynamic_names.add(node.module)

    # From-list C++ symbols are attributes exported by wrapper modules, not files.
    for source in app_root.glob("*.py"):
        tree = ast.parse(source.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("OCP."):
                for imported in node.names:
                    if imported.name != "*":
                        dynamic_names.add(f"{node.module}.{imported.name}")

    for old in output.glob("hook-OCP*.py"):
        old.unlink()
    template = "def pre_safe_import_module(api):\n    api.add_runtime_module(api.module_name)\n"
    for name in sorted(dynamic_names):
        if not name.startswith("OCP.") or any(ch in name for ch in "/\\:"):
            raise RuntimeError(f"Unexpected generated import name: {name!r}")
        (output / f"hook-{name}.py").write_text(template, encoding="utf-8")

    print(f"OCP package root: {package_root}")
    print(f"Inspected {len(wrapper_sources)} wrapper source/stub files.")
    print(f"Generated {len(dynamic_names)} exact OCP runtime-import hooks.")
    return len(dynamic_names)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
