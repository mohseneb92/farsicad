"""Generate PyInstaller pre-safe hooks for OCP's pybind11-exported names."""
from __future__ import annotations

import ast
import importlib.util
from pathlib import Path


def main() -> int:
    spec = importlib.util.find_spec("OCP")
    if spec is None or not spec.submodule_search_locations:
        raise RuntimeError("The installed OCP package could not be located.")
    package_root = Path(next(iter(spec.submodule_search_locations)))
    output = Path(__file__).resolve().parents[1] / "pyinstaller_hooks" / "pre_safe_import_module"
    output.mkdir(parents=True, exist_ok=True)

    dynamic_names: set[str] = {"OCP.OCP"}
    for source in package_root.rglob("*.py"):
        relative = source.relative_to(package_root)
        parts = list(relative.with_suffix("").parts)
        if parts and parts[-1] == "__init__":
            parts.pop()
        wrapper = "OCP" + ("." + ".".join(parts) if parts else "")
        try:
            tree = ast.parse(source.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeError) as exc:
            raise RuntimeError(f"Cannot inspect OCP wrapper {source}: {exc}") from exc

        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom) or not node.module:
                continue
            if node.module == "OCP.OCP" or node.module.startswith("OCP.OCP."):
                dynamic_names.add(node.module)
                for imported in node.names:
                    if imported.name != "*":
                        dynamic_names.add(f"{wrapper}.{imported.name}")

    for old in output.glob("hook-OCP*.py"):
        old.unlink()
    template = "def pre_safe_import_module(api):\n    api.add_runtime_module(api.module_name)\n"
    for name in sorted(dynamic_names):
        if not name.startswith("OCP.") or any(ch in name for ch in "/\\:"):
            raise RuntimeError(f"Unexpected generated import name: {name!r}")
        (output / f"hook-{name}.py").write_text(template, encoding="utf-8")

    print(f"Generated {len(dynamic_names)} exact OCP runtime-import hooks.")
    return len(dynamic_names)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
