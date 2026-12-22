"""Geometry-kernel boundary for FarsiCAD.

The current backend is a lightweight preview mesh. Exact B-Rep operations will
be supplied by a later OCCT backend without coupling the UI to that backend.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .model import box_mesh, extrude_mesh


@dataclass(frozen=True)
class KernelCapabilities:
    name: str
    exact_brep: bool
    mesh_preview: bool
    operations: tuple[str, ...]


class GeometryKernel(Protocol):
    @property
    def capabilities(self) -> KernelCapabilities: ...

    def create_box(self, x: float, y: float, z: float): ...

    def extrude_profile(self, profile, depth: float): ...


class PreviewMeshKernel:
    """Fallback renderer backend; not an exact solid-modeling kernel."""

    @property
    def capabilities(self) -> KernelCapabilities:
        return KernelCapabilities(
            name="FarsiCAD Preview Mesh",
            exact_brep=False,
            mesh_preview=True,
            operations=("box_preview", "polygon_extrusion_preview"),
        )

    def create_box(self, x: float, y: float, z: float):
        return box_mesh(x, y, z)

    def extrude_profile(self, profile, depth: float):
        return extrude_mesh(profile, depth)


def create_kernel() -> GeometryKernel:
    """Return the configured backend.

    Deliberately does not import optional CAD bindings at startup. This keeps
    the application launchable on the low-memory target while the OCCT backend
    is evaluated and packaged separately.
    """
    return PreviewMeshKernel()
