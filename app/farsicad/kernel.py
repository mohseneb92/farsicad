"""Geometry-kernel adapter with an exact Open CASCADE B-Rep backend."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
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
    """Fallback used only when the optional OCP module is unavailable."""
    @property
    def capabilities(self) -> KernelCapabilities:
        return KernelCapabilities("FarsiCAD Preview Mesh", False, True,
                                  ("box_preview", "polygon_extrusion_preview"))

    def create_box(self, x: float, y: float, z: float):
        return box_mesh(x, y, z)

    def extrude_profile(self, profile, depth: float):
        return extrude_mesh(profile, depth)

    def export_step(self, document, path):
        raise RuntimeError("برای خروجی STEP، هسته دقیق OCCT لازم است.")


class OpenCascadeKernel:
    """Build exact OCCT solids and export rebuilt project geometry as STEP."""
    def __init__(self):
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
        from OCP.BRepCheck import BRepCheck_Analyzer
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakePrism
        from OCP.IFSelect import IFSelect_RetDone
        from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
        from OCP.gp import gp_Pnt, gp_Vec

        self._MakeFace = BRepBuilderAPI_MakeFace
        self._MakePolygon = BRepBuilderAPI_MakePolygon
        self._Analyzer = BRepCheck_Analyzer
        self._MakeBox = BRepPrimAPI_MakeBox
        self._MakePrism = BRepPrimAPI_MakePrism
        self._Point = gp_Pnt
        self._Vector = gp_Vec
        self._StepWriter = STEPControl_Writer
        self._StepAsIs = STEPControl_AsIs
        self._StepDone = IFSelect_RetDone
        self.shapes = []
        self._shape_cache = {}

    @property
    def capabilities(self) -> KernelCapabilities:
        return KernelCapabilities(
            "Open CASCADE Technology (OCP)", True, True,
            ("exact_box_brep", "exact_polygon_extrusion_brep", "step_export", "shape_validation"),
        )

    def clear_cache(self):
        self.shapes.clear()
        self._shape_cache.clear()

    def _accept_shape(self, shape):
        if shape.IsNull() or not self._Analyzer(shape).IsValid():
            raise ValueError("هسته هندسی نتوانست یک حجم معتبر بسازد.")
        self.shapes.append(shape)
        return shape

    def create_box(self, x: float, y: float, z: float):
        key = ("box", float(x), float(y), float(z))
        if key not in self._shape_cache:
            p1 = self._Point(-x / 2, -y / 2, -z / 2)
            p2 = self._Point(x / 2, y / 2, z / 2)
            self._shape_cache[key] = self._accept_shape(self._MakeBox(p1, p2).Shape())
        return box_mesh(x, y, z)

    def extrude_profile(self, profile, depth: float):
        normalized = tuple((float(x), float(y)) for x, y in profile)
        key = ("extrude", normalized, float(depth))
        if key not in self._shape_cache:
            polygon = self._MakePolygon()
            for x, y in normalized:
                polygon.Add(self._Point(x, y, 0.0))
            polygon.Close()
            if not polygon.IsDone():
                raise ValueError("ساخت پروفایل بسته برای Pad ناموفق بود.")
            face = self._MakeFace(polygon.Wire()).Face()
            prism = self._MakePrism(face, self._Vector(0.0, 0.0, float(depth)))
            if not prism.IsDone():
                raise ValueError("عملیات Pad در هسته هندسی ناموفق بود.")
            self._shape_cache[key] = self._accept_shape(prism.Shape())
        return extrude_mesh(profile, depth)

    def rebuild_document(self, document):
        """Rebuild exact shapes from native parametric features."""
        self.clear_cache()
        for feature in document.features:
            if not feature.visible:
                continue
            if feature.kind == "box":
                self.create_box(**feature.parameters)
            elif feature.kind == "extrude":
                self.extrude_profile(feature.profile, feature.parameters["z"])
        return list(self.shapes)

    def export_step(self, document, path: str | Path):
        shapes = self.rebuild_document(document)
        if not shapes:
            raise ValueError("پروژه هیچ حجم قابل خروجی ندارد.")
        writer = self._StepWriter()
        for shape in shapes:
            status = writer.Transfer(shape, self._StepAsIs)
            if status != self._StepDone:
                raise RuntimeError("انتقال هندسه به قالب STEP ناموفق بود.")
        target = str(Path(path))
        status = writer.Write(target)
        if status != self._StepDone:
            raise RuntimeError("نوشتن فایل STEP ناموفق بود.")
        if not Path(target).is_file() or Path(target).stat().st_size == 0:
            raise RuntimeError("فایل STEP ساخته نشد یا خالی است.")
        return target


def create_kernel() -> GeometryKernel:
    """Prefer the exact OCCT backend; keep a graceful preview fallback."""
    try:
        return OpenCascadeKernel()
    except ImportError:
        return PreviewMeshKernel()
