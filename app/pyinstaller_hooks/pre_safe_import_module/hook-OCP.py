"""Teach PyInstaller about OCP's runtime-generated pybind11 submodules.

OCP ships one native extension that exposes many module-like namespaces.
Its thin Python wrappers import those namespaces and exported C++ symbols
through OCP.OCP.*. PyInstaller's static module graph cannot see those
runtime-provided names, even though the extension resolves them at runtime.
Register the exact names referenced by the installed wrapper sources; do
not disable missing-import diagnostics globally.
"""
from __future__ import annotations

import ast
from pathlib import Path

from PyInstaller.utils.hooks import get_package_paths


def pre_safe_import_module(api):
    _, package_dir = get_package_paths("OCP")
    root = Path(package_dir)
    api.add_runtime_module("OCP.OCP")

    for source in root.rglob("*.py"):
        relative = source.relative_to(root)
        parts = list(relative.with_suffix("").parts)
        if parts and parts[-1] == "__init__":
            parts.pop()
        if not parts:
            continue

        wrapper_name = "OCP." + ".".join(parts)
        native_namespace = "OCP.OCP." + ".".join(parts)
        api.add_runtime_module(native_namespace)

        try:
            tree = ast.parse(source.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeError):
            continue

        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom) or not node.module:
                continue
            if not node.module.startswith("OCP.OCP"):
                continue
            for imported in node.names:
                if imported.name != "*":
                    # These are exported pybind11 symbols, not separate files.
                    api.add_runtime_module(f"{wrapper_name}.{imported.name}")
