"""Geometry-kernel adapter with an exact Open CASCADE B-Rep backend."""
from __future__ import annotations

import base64
import gzip
import tempfile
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
    def extrude_profile(self, profile, depth: float, plane: str = "XY"): ...


class PreviewMeshKernel:
    """Fallback used only when the optional OCP module is unavailable."""
    @property
    def capabilities(self) -> KernelCapabilities:
        return KernelCapabilities("FarsiCAD Preview Mesh", False, True,
                                  ("box_preview", "polygon_extrusion_preview"))

    def create_box(self, x: float, y: float, z: float):
        return box_mesh(x, y, z)

    def extrude_profile(self, profile, depth: float, plane: str = "XY"):
        return extrude_mesh(profile, depth, plane)

    def export_step(self, document, path):
        raise RuntimeError("برای خروجی STEP، هسته دقیق OCCT لازم است.")
    def import_step(self, path):
        raise RuntimeError("برای ورود فایل STEP، هسته دقیق OCCT لازم است.")
    def import_stl(self, path):
        raise RuntimeError("برای ورود فایل STL، هسته دقیق OCCT لازم است.")
    def import_obj(self, path):
        raise RuntimeError("برای ورود فایل OBJ، هسته دقیق OCCT لازم است.")


class OpenCascadeKernel:
    """Build exact OCCT solids and export rebuilt project geometry as STEP."""
    def __init__(self):
        from OCP.BRepBuilderAPI import (BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon,
                                        BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeWire,
                                        BRepBuilderAPI_Transform)
        from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse, BRepAlgoAPI_Common
        from OCP.BRepMesh import BRepMesh_IncrementalMesh
        from OCP.BRep import BRep_Tool
        from OCP.BRepAdaptor import BRepAdaptor_Curve
        from OCP.TopExp import TopExp, TopExp_Explorer
        from OCP.collections import IndexedMap_TopoDS_Shape_TopTools_ShapeMapHasher
        from OCP.TopAbs import TopAbs_FACE, TopAbs_EDGE, TopAbs_SOLID, TopAbs_SHELL, TopAbs_REVERSED
        from OCP.TopoDS import TopoDS
        from OCP.TopLoc import TopLoc_Location
        from OCP.BRepCheck import BRepCheck_Analyzer
        from OCP.BRepExtrema import BRepExtrema_DistShapeShape
        from OCP.BRepGProp import BRepGProp
        from OCP.GProp import GProp_GProps
        from OCP.Bnd import Bnd_Box
        from OCP.BRepBndLib import BRepBndLib
        from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet, BRepFilletAPI_MakeChamfer
        from OCP.BRepPrimAPI import (BRepPrimAPI_MakeBox, BRepPrimAPI_MakePrism,
                                     BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakeRevol)
        from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections
        from OCP.IFSelect import IFSelect_RetDone
        from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer, STEPControl_Reader
        from OCP.IGESControl import IGESControl_Writer, IGESControl_Reader
        from OCP.gp import gp_Pnt, gp_Vec, gp_Trsf, gp_Ax1, gp_Ax2, gp_Dir, gp_Circ

        self._MakeFace = BRepBuilderAPI_MakeFace
        self._MakePolygon = BRepBuilderAPI_MakePolygon
        self._MakeEdge = BRepBuilderAPI_MakeEdge
        self._MakeWire = BRepBuilderAPI_MakeWire
        self._Circle = gp_Circ
        self._Analyzer = BRepCheck_Analyzer
        self._ShapeDistance = BRepExtrema_DistShapeShape
        self._VolumeProperties = BRepGProp.VolumeProperties_s
        self._SurfaceProperties = BRepGProp.SurfaceProperties_s
        self._LinearProperties = BRepGProp.LinearProperties_s
        self._GProps = GProp_GProps
        self._BoundingBox = Bnd_Box
        # AddOptimal_s avoids expanding the box by per-subshape tolerances.
        self._AddShapeToBounds = BRepBndLib.AddOptimal_s
        self._MakeBox = BRepPrimAPI_MakeBox
        self._MakePrism = BRepPrimAPI_MakePrism
        self._MakeCylinder = BRepPrimAPI_MakeCylinder
        self._MakeRevol = BRepPrimAPI_MakeRevol
        self._ThruSections = BRepOffsetAPI_ThruSections
        self._Axis = gp_Ax1
        self._Direction = gp_Dir
        self._Cut = BRepAlgoAPI_Cut
        self._Fuse = BRepAlgoAPI_Fuse
        self._Common = BRepAlgoAPI_Common
        self._Axis2 = gp_Ax2
        self._Mesh = BRepMesh_IncrementalMesh
        self._Explorer = TopExp_Explorer
        self._MapShapes = TopExp.MapShapes_s
        self._IndexedShapeMap = IndexedMap_TopoDS_Shape_TopTools_ShapeMapHasher
        self._TopAbsFace = TopAbs_FACE
        self._TopAbsEdge = TopAbs_EDGE
        self._TopAbsSolid = TopAbs_SOLID
        self._TopAbsShell = TopAbs_SHELL
        self._MakeFillet = BRepFilletAPI_MakeFillet
        self._MakeChamfer = BRepFilletAPI_MakeChamfer
        self._TopAbsReversed = TopAbs_REVERSED
        self._TopoDS = TopoDS
        self._Triangulation = BRep_Tool.Triangulation_s
        self._CurveAdaptor = BRepAdaptor_Curve
        self._Location = TopLoc_Location
        self._Point = gp_Pnt
        self._Vector = gp_Vec
        self._Transform = BRepBuilderAPI_Transform
        self._Transform3D = gp_Trsf
        self._StepWriter = STEPControl_Writer
        self._StepReader = STEPControl_Reader
        self._StepAsIs = STEPControl_AsIs
        self._StepDone = IFSelect_RetDone
        self._IGESWriter = IGESControl_Writer
        self._IGESReader = IGESControl_Reader
        from OCP.BRep import BRep_Builder
        from OCP.TopoDS import TopoDS_Compound
        self._BRepBuilder = BRep_Builder
        self._Compound = TopoDS_Compound
        self.shapes = []
        self._shape_cache = {}

    @property
    def capabilities(self) -> KernelCapabilities:
        return KernelCapabilities(
            "Open CASCADE Technology (OCP)", True, True,
            ("exact_box_brep", "exact_polygon_extrusion_brep", "solid_loft",
             "boolean_pocket", "boolean_hole", "full_revolve", "edge_fillet", "edge_chamfer", "linear_pattern", "circular_pattern", "rectangular_pattern", "mirror", "step_import", "step_export", "iges_import", "iges_export", "stl_import_mesh", "obj_import_mesh", "stl_export", "obj_export", "shape_validation"),
        )

    def clear_cache(self):
        self.shapes.clear()
        self._shape_cache.clear()

    def validate_shape(self, shape) -> dict:
        """Return actionable B-Rep integrity diagnostics without modifying the shape."""
        if shape is None or shape.IsNull():
            return {
                "is_valid": False, "is_solid": False, "solid_count": 0,
                "shell_count": 0, "face_count": 0, "edge_count": 0,
                "volume": 0.0, "surface_area": 0.0,
                "center_of_mass": (0.0, 0.0, 0.0),
                "bounding_box": {"min": (0.0, 0.0, 0.0), "max": (0.0, 0.0, 0.0), "size": (0.0, 0.0, 0.0)},
                "issues": ["هندسه تهی است."],
            }

        def count_subshapes(kind):
            # Explorer counts shared edges once per adjacent face. Use an
            # indexed topological map so every distinct B-Rep subshape is
            # counted exactly once, matching topology_catalog semantics.
            shape_map = self._IndexedShapeMap()
            self._MapShapes(shape, kind, shape_map)
            return int(shape_map.Extent())

        analyzer_valid = bool(self._Analyzer(shape).IsValid())
        solid_count = count_subshapes(self._TopAbsSolid)
        shell_count = count_subshapes(self._TopAbsShell)
        face_count = count_subshapes(self._TopAbsFace)
        edge_count = count_subshapes(self._TopAbsEdge)
        volume_props, surface_props = self._GProps(), self._GProps()
        self._VolumeProperties(shape, volume_props)
        self._SurfaceProperties(shape, surface_props)
        volume = abs(float(volume_props.Mass()))
        surface_area = abs(float(surface_props.Mass()))
        center = volume_props.CentreOfMass() if solid_count else surface_props.CentreOfMass()
        center_of_mass = (float(center.X()), float(center.Y()), float(center.Z()))
        bounds = self._BoundingBox()
        # OCCT Bnd_Box has a default 1e-7 gap; clear it so the report
        # contains exact geometric extents rather than padded bounds.
        bounds.SetGap(0.0)
        self._AddShapeToBounds(shape, bounds)
        minimum = bounds.CornerMin()
        maximum = bounds.CornerMax()
        xmin, ymin, zmin = float(minimum.X()), float(minimum.Y()), float(minimum.Z())
        xmax, ymax, zmax = float(maximum.X()), float(maximum.Y()), float(maximum.Z())
        bounding_box = {
            "min": (xmin, ymin, zmin),
            "max": (xmax, ymax, zmax),
            "size": (xmax - xmin, ymax - ymin, zmax - zmin),
        }
        issues = []
        if not analyzer_valid:
            issues.append("کنترل توپولوژی OCCT خطا یا ناسازگاری هندسی گزارش کرد.")
        if solid_count == 0:
            issues.append("هیچ حجم بسته‌ای (Solid) در هندسه وجود ندارد.")
        if solid_count > 1:
            issues.append(f"هندسه شامل {solid_count} حجم مستقل است.")
        if face_count == 0:
            issues.append("هندسه فاقد سطح (Face) است.")
        if edge_count == 0:
            issues.append("هندسه فاقد لبه (Edge) است.")
        if solid_count and volume <= 1.0e-12:
            issues.append("حجم هندسی صفر یا بسیار کوچک است.")
        is_solid = analyzer_valid and solid_count > 0 and volume > 1.0e-12
        return {
            "is_valid": analyzer_valid and is_solid,
            "is_solid": is_solid,
            "solid_count": solid_count,
            "shell_count": shell_count,
            "face_count": face_count,
            "edge_count": edge_count,
            "volume": volume,
            "surface_area": surface_area,
            "center_of_mass": center_of_mass,
            "bounding_box": bounding_box,
            "issues": issues,
        }

    def analyze_thickness(self, shape, tolerance: float = 1.0e-6) -> dict:
        """Estimate minimum spacing between non-adjacent B-Rep faces.

        This is a conservative face-to-face spacing diagnostic, not a
        full local-thickness ray-casting algorithm. Adjacent faces sharing
        an edge are excluded; curved/complex walls may need denser analysis.
        """
        from math import isfinite

        if isinstance(tolerance, bool):
            raise ValueError("تلرانس ضخامت باید عددی متناهی و مثبت باشد.")
        try:
            tolerance = float(tolerance)
        except (TypeError, ValueError) as exc:
            raise ValueError("تلرانس ضخامت باید عددی متناهی و مثبت باشد.") from exc
        if not isfinite(tolerance) or tolerance <= 0.0:
            raise ValueError("تلرانس ضخامت باید عددی متناهی و مثبت باشد.")
        report = self.validate_shape(shape)
        if not report["is_valid"]:
            raise ValueError("برای بررسی ضخامت، قطعه باید یک B-Rep معتبر و بسته باشد: "
                             + " ".join(report["issues"]))

        face_map = self._IndexedShapeMap()
        self._MapShapes(shape, self._TopAbsFace, face_map)
        faces = [face_map.FindKey(index) for index in range(1, face_map.Extent() + 1)]
        if len(faces) < 4:
            raise ValueError("برای برآورد ضخامت، دست‌کم چهار سطح لازم است.")

        edge_maps = []
        for face in faces:
            edge_map = self._IndexedShapeMap()
            self._MapShapes(face, self._TopAbsEdge, edge_map)
            edge_maps.append([edge_map.FindKey(index)
                              for index in range(1, edge_map.Extent() + 1)])

        candidates = []
        for first_index in range(len(faces)):
            first_edges = edge_maps[first_index]
            for second_index in range(first_index + 1, len(faces)):
                # Exclude topologically adjacent faces: their distance is zero
                # by construction and is not a wall-thickness measurement.
                if any(first_edge.IsSame(second_edge)
                       for first_edge in first_edges
                       for second_edge in edge_maps[second_index]):
                    continue
                distance = self._ShapeDistance(faces[first_index], faces[second_index])
                distance.Perform()
                if not distance.IsDone():
                    continue
                value = float(distance.Value())
                if isfinite(value) and value > tolerance:
                    candidates.append((value, first_index + 1, second_index + 1))

        if not candidates:
            raise ValueError("فاصله معتبر بین سطوح غیرمجاور برای برآورد ضخامت پیدا نشد.")
        value, first_face, second_face = min(candidates)
        return {
            "status": "estimated",
            "method": "minimum_non_adjacent_face_spacing",
            "minimum_thickness_mm": value,
            "first_face_index": first_face,
            "second_face_index": second_face,
            "face_pair_count": len(candidates),
            "tolerance_mm": tolerance,
            "is_local_thickness_analysis": False,
            "limitations": [
                "این مقدار کمترین فاصله بین سطوح غیرمجاور است، نه تحلیل کامل ضخامت موضعی.",
                "برای پوسته‌ها و هندسه‌های منحنی پیچیده، بررسی تکمیلی لازم است.",
            ],
        }

    def validate_shapes(self, shapes) -> dict:
        """Validate a collection and retain per-shape diagnostics."""
        reports = [self.validate_shape(shape) for shape in shapes]
        invalid_indices = [index for index, report in enumerate(reports)
                           if not report["is_valid"]]
        return {
            "is_valid": not invalid_indices,
            "shape_count": len(reports),
            "invalid_indices": invalid_indices,
            "shapes": reports,
        }

    def check_interferences(self, shapes, volume_tolerance: float = 1.0e-7) -> dict:
        """Find positive-volume intersections between distinct valid solid bodies.

        The tolerance is expressed in model units (mm^3). Face/edge contact
        without shared volume is not classified as an interference.
        """
        from math import isfinite

        if isinstance(volume_tolerance, bool):
            raise ValueError("تلرانس حجم باید عددی متناهی و نامنفی باشد.")
        try:
            tolerance = float(volume_tolerance)
        except (TypeError, ValueError) as exc:
            raise ValueError("تلرانس حجم باید عددی متناهی و نامنفی باشد.") from exc
        if not isfinite(tolerance) or tolerance < 0.0:
            raise ValueError("تلرانس حجم باید عددی متناهی و نامنفی باشد.")
        if shapes is None or isinstance(shapes, (str, bytes)):
            raise ValueError("فهرست بدنه‌ها معتبر نیست.")
        try:
            bodies = list(shapes)
        except TypeError as exc:
            raise ValueError("فهرست بدنه‌ها معتبر نیست.") from exc

        for index, shape in enumerate(bodies):
            report = self.validate_shape(shape)
            if not report["is_valid"]:
                raise ValueError(
                    f"بدنه شماره {index + 1} برای بررسی تداخل معتبر نیست: "
                    + " ".join(report["issues"])
                )

        pairs = []
        for first_index in range(len(bodies)):
            for second_index in range(first_index + 1, len(bodies)):
                common = self._Common(bodies[first_index], bodies[second_index])
                common.Build()
                if not common.IsDone():
                    raise RuntimeError(
                        f"محاسبه اشتراک بدنه‌های {first_index + 1} و {second_index + 1} ناموفق بود."
                    )
                common_shape = common.Shape()
                if common_shape.IsNull():
                    overlap_volume = 0.0
                else:
                    properties = self._GProps()
                    self._VolumeProperties(common_shape, properties)
                    overlap_volume = abs(float(properties.Mass()))
                if overlap_volume > tolerance:
                    pairs.append({
                        "first_index": first_index,
                        "second_index": second_index,
                        "overlap_volume_mm3": overlap_volume,
                    })
        return {
            "body_count": len(bodies),
            "pair_count": len(bodies) * (len(bodies) - 1) // 2,
            "interference_count": len(pairs),
            "has_interference": bool(pairs),
            "interferences": pairs,
            "volume_tolerance_mm3": tolerance,
        }

    def mass_properties(self, shape, density_kg_m3: float | None = None, material: str | None = None) -> dict:
        """Return validated solid mass properties; model dimensions are in mm."""
        from math import isfinite

        report = self.validate_shape(shape)
        if not report["is_valid"]:
            details = " ".join(report["issues"]) or "هندسه حجم معتبر ندارد."
            raise ValueError(f"محاسبه خواص جرمی برای هندسه نامعتبر ممکن نیست: {details}")

        if material is not None and density_kg_m3 is not None:
            raise ValueError("چگالی مستقیم و نام ماده را هم‌زمان وارد نکنید.")
        material_name = None
        if material is not None:
            from .materials import get_material
            selected_material = get_material(material)
            density_kg_m3 = selected_material.density_kg_m3
            material_name = selected_material.name

        result = {
            "volume_mm3": report["volume"],
            "surface_area_mm2": report["surface_area"],
            "center_of_mass_mm": report["center_of_mass"],
            "bounding_box_mm": report["bounding_box"],
        }
        if density_kg_m3 is not None:
            if isinstance(density_kg_m3, bool):
                raise ValueError("چگالی باید عددی مثبت و متناهی بر حسب kg/m³ باشد.")
            try:
                density = float(density_kg_m3)
            except (TypeError, ValueError) as exc:
                raise ValueError("چگالی باید عددی مثبت و متناهی بر حسب kg/m³ باشد.") from exc
            if not isfinite(density) or density <= 0.0:
                raise ValueError("چگالی باید عددی مثبت و متناهی بر حسب kg/m³ باشد.")
            result["density_kg_m3"] = density
            result["mass_kg"] = report["volume"] * 1.0e-9 * density
            if material_name is not None:
                result["material"] = material_name
        return result

    def assembly_mass_properties(self, bodies) -> dict:
        """Aggregate independent solid bodies with optional per-body material."""
        from math import isfinite

        if isinstance(bodies, (str, bytes)) or bodies is None:
            raise ValueError("فهرست بدنه‌های مونتاژ باید غیرخالی باشد.")
        try:
            entries = list(bodies)
        except TypeError as exc:
            raise ValueError("فهرست بدنه‌های مونتاژ معتبر نیست.") from exc
        if not entries:
            raise ValueError("فهرست بدنه‌های مونتاژ نباید خالی باشد.")

        reports = []
        for index, body in enumerate(entries):
            if not isinstance(body, dict) or "shape" not in body:
                raise ValueError(f"تعریف بدنه شماره {index + 1} معتبر نیست.")
            if "material" in body and "density_kg_m3" in body:
                raise ValueError("برای هر بدنه فقط ماده یا چگالی مستقیم را مشخص کنید.")
            reports.append(self.mass_properties(
                body["shape"],
                density_kg_m3=body.get("density_kg_m3"),
                material=body.get("material"),
            ))

        total_volume = sum(item["volume_mm3"] for item in reports)
        total_area = sum(item["surface_area_mm2"] for item in reports)
        if total_volume <= 0.0 or not isfinite(total_volume):
            raise ValueError("حجم کل بدنه‌های مونتاژ معتبر نیست.")
        volume_center = tuple(
            sum(item["center_of_mass_mm"][axis] * item["volume_mm3"] for item in reports) / total_volume
            for axis in range(3)
        )
        result = {
            "body_count": len(reports),
            "volume_mm3": total_volume,
            "surface_area_mm2": total_area,
            "center_of_volume_mm": volume_center,
            "bodies": reports,
        }
        if all("mass_kg" in item for item in reports):
            total_mass = sum(item["mass_kg"] for item in reports)
            if total_mass <= 0.0 or not isfinite(total_mass):
                raise ValueError("جرم کل بدنه‌های مونتاژ معتبر نیست.")
            result["mass_kg"] = total_mass
            result["center_of_mass_mm"] = tuple(
                sum(item["center_of_mass_mm"][axis] * item["mass_kg"] for item in reports) / total_mass
                for axis in range(3)
            )
        return result

    def document_mass_properties(self, document) -> dict:
        """Report material-aware mass properties using exact rebuild provenance."""
        shapes = self.rebuild_document(document)
        sources = list(self.last_rebuild_body_sources)
        if len(shapes) != len(sources):
            raise RuntimeError("ردیابی منشأ بدنه‌ها با خروجی بازسازی هندسه هم‌خوانی ندارد.")
        features = {feature.id: feature for feature in document.features}
        body_indices_by_feature = {}
        for source in sources:
            body_indices_by_feature.setdefault(source["feature_id"], set()).add(source["body_index"])
        for feature in document.features:
            body_materials = feature.parameters.get("body_materials", {})
            if not isinstance(body_materials, dict):
                raise ValueError(f"فهرست مواد بدنه‌های ویژگی «{feature.name}» معتبر نیست.")
            valid_indices = body_indices_by_feature.get(feature.id, set())
            for body_key in body_materials:
                if (not isinstance(body_key, str) or not body_key.isdigit()
                        or str(int(body_key)) != body_key or int(body_key) not in valid_indices):
                    raise ValueError(
                        f"شماره بدنه {body_key!r} برای ویژگی «{feature.name}» وجود ندارد؛ "
                        "مدل STEP را بازسازی و شماره بدنه را بررسی کنید."
                    )
        entries = []
        for shape, source in zip(shapes, sources):
            feature = features.get(source["feature_id"])
            if feature is None:
                raise RuntimeError("ویژگی منشأ بدنه در سند پیدا نشد.")
            entry = {"shape": shape, "feature_id": feature.id,
                     "feature_name": feature.name, "body_index": source["body_index"]}
            body_materials = feature.parameters.get("body_materials", {})
            body_assignment = body_materials.get(str(source["body_index"]), {})
            if not isinstance(body_assignment, dict):
                raise ValueError(
                    f"تعریف ماده برای بدنه شماره {source['body_index']} در ویژگی «{feature.name}» معتبر نیست."
                )
            assignment_keys = set(body_assignment)
            if (assignment_keys - {"material", "density_kg_m3"}
                    or len(assignment_keys) > 1):
                raise ValueError(
                    f"برای بدنه شماره {source['body_index']} در ویژگی «{feature.name}» "
                    "فقط یک ماده یا چگالی معتبر تعریف کنید."
                )
            if "material" in body_assignment:
                entry["material"] = body_assignment["material"]
            elif "density_kg_m3" in body_assignment:
                entry["density_kg_m3"] = body_assignment["density_kg_m3"]
            elif "material" in feature.parameters:
                entry["material"] = feature.parameters["material"]
            elif "density_kg_m3" in feature.parameters:
                entry["density_kg_m3"] = feature.parameters["density_kg_m3"]
            entries.append(entry)
        if not entries:
            return {"body_count": 0, "volume_mm3": 0.0, "surface_area_mm2": 0.0,
                    "center_of_volume_mm": None, "bodies": [],
                    "mass_assigned": False, "unassigned_body_count": 0}
        assembly = self.assembly_mass_properties(entries)
        reports = []
        for entry, report in zip(entries, assembly["bodies"]):
            reports.append({"feature_id": entry["feature_id"],
                            "feature_name": entry["feature_name"],
                            "body_index": entry["body_index"], **report})
        result = {**assembly, "bodies": reports}
        assigned = sum("mass_kg" in report for report in reports)
        result["mass_assigned"] = assigned == len(reports)
        result["unassigned_body_count"] = len(reports) - assigned
        if assigned != len(reports):
            result.pop("mass_kg", None)
            result.pop("center_of_mass_mm", None)
        return result

    def _accept_shape(self, shape):
        if shape.IsNull() or not self._Analyzer(shape).IsValid():
            raise ValueError("هسته هندسی نتوانست یک حجم معتبر بسازد.")
        self.shapes.append(shape)
        return shape

    def _shape_volume(self, shape) -> float:
        if shape is None or shape.IsNull():
            return 0.0
        properties = self._GProps()
        self._VolumeProperties(shape, properties)
        return abs(float(properties.Mass()))

    def _build_boolean(self, builder, operation: str):
        """Build a Boolean operation and reject null or invalid OCCT results."""
        try:
            builder.Build()
        except Exception as exc:
            raise ValueError(f"اجرای عملیات هندسی {operation} در هسته OCCT ناموفق بود: {exc}") from exc
        if not builder.IsDone():
            raise ValueError(f"عملیات هندسی {operation} توسط هسته OCCT کامل نشد.")
        result = builder.Shape()
        report = self.validate_shape(result)
        if not report["is_valid"]:
            details = " ".join(report["issues"]) or "خروجی حجم معتبر ندارد."
            raise ValueError(f"خروجی عملیات {operation} نامعتبر است: {details}")
        return result, report

    def _accept_cut_result(self, base_shape, result_shape, operation: str):
        """Reject invalid Boolean results and cuts that remove no material."""
        report = self.validate_shape(result_shape)
        if not report["is_valid"]:
            details = " ".join(report["issues"]) or "خروجی حجم معتبر ندارد."
            raise ValueError(f"خروجی هندسی عملیات {operation} نامعتبر است: {details}")
        base_volume = self._shape_volume(base_shape)
        result_volume = report["volume"]
        tolerance = max(1.0e-8, base_volume * 1.0e-9)
        if base_volume <= tolerance or result_volume >= base_volume - tolerance:
            raise ValueError(f"عملیات {operation} هیچ ماده‌ای از قطعه حذف نکرد؛ محل و عمق برش را بررسی کنید.")
        if result_volume <= tolerance:
            raise ValueError(f"عملیات {operation} تمام حجم قطعه را حذف کرده است.")

        # A smaller total volume is not sufficient: a faulty cut result could
        # also contain unrelated material outside the original body.
        try:
            added_material = self._Cut(result_shape, base_shape)
            added_material.Build()
            if not added_material.IsDone():
                raise ValueError("محاسبه ماده خارج از قطعه کامل نشد.")
            added_volume = self._shape_volume(added_material.Shape())
        except Exception as exc:
            raise ValueError(
                f"کنترل عدم افزودن ماده در عملیات {operation} ناموفق بود: {exc}"
            ) from exc
        if added_volume > tolerance:
            raise ValueError(
                f"خروجی عملیات {operation} شامل ماده‌ای خارج از قطعه پایه است."
            )
        return self._accept_shape(result_shape)

    def _accept_fuse_result(self, result_shape, input_shapes, operation: str):
        """Reject a fuse result that fails to contain every input shape."""
        report = self.validate_shape(result_shape)
        if not report["is_valid"]:
            details = " ".join(report["issues"]) or "خروجی حجم معتبر ندارد."
            raise ValueError(f"خروجی ادغام {operation} نامعتبر است: {details}")

        inputs = tuple(input_shapes)
        if not inputs:
            raise ValueError(f"ادغام {operation} بدون هندسه ورودی قابل پذیرش نیست.")

        for index, input_shape in enumerate(inputs, start=1):
            input_report = self.validate_shape(input_shape)
            if not input_report["is_valid"]:
                raise ValueError(
                    f"هندسه ورودی شماره {index} در ادغام {operation} نامعتبر است."
                )
            tolerance = max(1.0e-8, input_report["volume"] * 1.0e-9)
            try:
                missing = self._Cut(input_shape, result_shape)
                missing.Build()
                if not missing.IsDone():
                    raise ValueError("محاسبه ماده ازدست‌رفته کامل نشد.")
                missing_shape = missing.Shape()
                missing_volume = self._shape_volume(missing_shape)
            except Exception as exc:
                raise ValueError(
                    f"کنترل حفظ هندسه ورودی شماره {index} در ادغام {operation} ناموفق بود: {exc}"
                ) from exc
            if missing_volume > tolerance:
                raise ValueError(
                    f"ادغام {operation} بخشی از هندسه ورودی شماره {index} را حذف کرده است."
                )

        return self._accept_shape(result_shape)

    def _accept_feature_result(self, base_shape, result_shape, operation: str):
        """Accept a valid feature result only when it preserves the body's solid structure and changes geometry."""
        base_report = self.validate_shape(base_shape)
        if not base_report["is_valid"]:
            raise ValueError(f"هندسه ورودی عملیات {operation} نامعتبر است.")
        result_report = self.validate_shape(result_shape)
        if not result_report["is_valid"]:
            details = " ".join(result_report["issues"]) or "خروجی حجم معتبر ندارد."
            raise ValueError(f"خروجی عملیات {operation} نامعتبر است: {details}")
        if result_report["solid_count"] != base_report["solid_count"]:
            raise ValueError(f"عملیات {operation} ساختار تعداد حجم‌های قطعه را تغییر داده است.")
        volume_tolerance = max(1.0e-8, base_report["volume"] * 1.0e-9)
        area_tolerance = max(1.0e-8, base_report["surface_area"] * 1.0e-9)
        volume_changed = abs(result_report["volume"] - base_report["volume"]) > volume_tolerance
        area_changed = abs(result_report["surface_area"] - base_report["surface_area"]) > area_tolerance
        topology_changed = (
            result_report["face_count"] != base_report["face_count"]
            or result_report["edge_count"] != base_report["edge_count"]
        )
        if not (volume_changed or area_changed or topology_changed):
            raise ValueError(f"عملیات {operation} هیچ تغییری در هندسه ایجاد نکرده است.")
        return self._accept_shape(result_shape)

    def _build_feature(self, builder, base_shape, operation: str):
        """Build a feature operation and normalize OCCT failures into actionable errors."""
        try:
            builder.Build()
        except Exception as exc:
            raise ValueError(f"اجرای عملیات {operation} در هسته OCCT ناموفق بود: {exc}") from exc
        if not builder.IsDone():
            raise ValueError(f"عملیات {operation} ناموفق بود؛ هندسه ورودی و پارامترها را بررسی کنید.")
        try:
            result = builder.Shape()
        except Exception as exc:
            raise ValueError(f"دریافت خروجی عملیات {operation} از هسته OCCT ناموفق بود: {exc}") from exc
        return self._accept_feature_result(base_shape, result, operation)

    def create_box(self, x: float, y: float, z: float):
        key = ("box", float(x), float(y), float(z))
        if key not in self._shape_cache:
            p1 = self._Point(-x / 2, -y / 2, -z / 2)
            p2 = self._Point(x / 2, y / 2, z / 2)
            self._shape_cache[key] = self._accept_shape(self._MakeBox(p1, p2).Shape())
        return box_mesh(x, y, z)

    def extrude_profile(self, profile, depth: float, plane: str = "XY"):
        normalized = tuple((float(x), float(y)) for x, y in profile)
        key = ("extrude", normalized, float(depth), plane)
        if key not in self._shape_cache:
            polygon = self._MakePolygon()
            for x, y in normalized:
                polygon.Add(self._Point(*({"XY": (x, y, 0.0), "XZ": (x, 0.0, y), "YZ": (0.0, x, y)}[plane])))
            polygon.Close()
            if not polygon.IsDone():
                raise ValueError("ساخت پروفایل بسته برای Pad ناموفق بود.")
            face = self._MakeFace(polygon.Wire()).Face()
            direction = {"XY": (0.0, 0.0, 1.0), "XZ": (0.0, -1.0, 0.0), "YZ": (1.0, 0.0, 0.0)}[plane]
            prism = self._MakePrism(face, self._Vector(*(component * float(depth) for component in direction)))
            if not prism.IsDone():
                raise ValueError("عملیات Pad در هسته هندسی ناموفق بود.")
            self._shape_cache[key] = self._accept_shape(prism.Shape())
        return extrude_mesh(profile, depth)

    def revolve_profile(self, profile, axis_x: float, angle_degrees: float = 360.0,
                        plane: str = "XY"):
        """Create a validated exact 360-degree revolve on a principal sketch plane."""
        from math import isfinite, pi

        try:
            normalized = tuple((float(x), float(y)) for x, y in profile)
            axis_position = float(axis_x)
            angle = float(angle_degrees)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("مختصات، محور یا زاویه Revolve معتبر نیست.") from exc
        if not isfinite(axis_position) or not isfinite(angle) or any(
            not isfinite(value) for point in normalized for value in point
        ):
            raise ValueError("مختصات، محور و زاویه Revolve باید اعداد محدود و معتبر باشند.")
        if len(normalized) < 3 or len(set(normalized)) < 3:
            raise ValueError("پروفایل Revolve باید حداقل سه رأس متمایز داشته باشد.")
        if not 0 < angle <= 360:
            raise ValueError("زاویه Revolve باید بین صفر و ۳۶۰ درجه باشد.")
        if abs(angle - 360.0) > 1e-7:
            raise ValueError("در این نسخه فقط دوران کامل ۳۶۰ درجه پشتیبانی می‌شود.")
        if plane not in ("XY", "XZ", "YZ"):
            raise ValueError("صفحه Revolve باید XY، XZ یا YZ باشد.")
        if any(x < axis_position - 1e-7 for x, _ in normalized):
            raise ValueError("پروفایل نباید از محور دوران عبور کند.")

        point_map = {
            "XY": lambda x, y: (x, y, 0.0),
            "XZ": lambda x, y: (x, 0.0, y),
            "YZ": lambda x, y: (0.0, x, y),
        }
        axis_map = {
            "XY": ((axis_position, 0.0, 0.0), (0.0, 1.0, 0.0)),
            "XZ": ((axis_position, 0.0, 0.0), (0.0, 0.0, 1.0)),
            "YZ": ((0.0, axis_position, 0.0), (0.0, 0.0, 1.0)),
        }
        polygon = self._MakePolygon()
        for x, y in normalized:
            polygon.Add(self._Point(*point_map[plane](x, y)))
        polygon.Close()
        if not polygon.IsDone():
            raise ValueError("ساخت پروفایل Revolve ناموفق بود.")
        try:
            face = self._MakeFace(polygon.Wire()).Face()
        except Exception as exc:
            raise ValueError(f"پروفایل Revolve یک سطح بسته معتبر تشکیل نمی‌دهد: {exc}") from exc
        if not self._Analyzer(face).IsValid():
            raise ValueError("پروفایل Revolve خودتقاطع یا از نظر هندسی نامعتبر است.")

        axis_origin, axis_direction = axis_map[plane]
        axis = self._Axis(self._Point(*axis_origin), self._Direction(*axis_direction))
        try:
            builder = self._MakeRevol(face, axis, 2.0 * pi, True)
            if not builder.IsDone():
                raise ValueError("عملیات Revolve در هسته هندسی ناموفق بود.")
            result = builder.Shape()
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(f"اجرای Revolve در هسته OCCT ناموفق بود: {exc}") from exc

        report = self.validate_shape(result)
        if not report["is_valid"] or report["solid_count"] != 1:
            details = " ".join(report["issues"]) or "Revolve باید دقیقاً یک حجم بسته معتبر تولید کند."
            raise ValueError(f"خروجی Revolve نامعتبر است: {details}")
        return self._accept_shape(result)

    def loft_profiles(self, profiles, heights, ruled: bool = False):
        """Build a validated solid OCCT loft through ordered closed polygon sections."""
        from math import isfinite

        if len(profiles) < 2 or len(profiles) != len(heights):
            raise ValueError("Loft به حداقل دو مقطع و ارتفاع متناظر نیاز دارد.")
        try:
            normalized = [
                tuple((float(x), float(y)) for x, y in profile)
                for profile in profiles
            ]
            levels = tuple(float(z) for z in heights)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("مختصات یا ارتفاع مقاطع Loft عددی و معتبر نیست.") from exc

        if any(not isfinite(value) for z in levels for value in (z,)):
            raise ValueError("ارتفاع مقاطع Loft باید عدد محدود و معتبر باشد.")
        if any(not isfinite(value) for profile in normalized for point in profile for value in point):
            raise ValueError("مختصات مقاطع Loft باید عدد محدود و معتبر باشد.")
        count = len(normalized[0])
        if count < 3 or any(len(profile) != count for profile in normalized):
            raise ValueError("تعداد رأس‌های مقاطع Loft باید یکسان و حداقل سه باشد.")
        if len(set(levels)) != len(levels):
            raise ValueError("ارتفاع مقاطع Loft باید متفاوت باشد.")

        builder = self._ThruSections(True, bool(ruled), 1.0e-6)
        for profile, z in zip(normalized, levels):
            if len(set(profile)) < 3:
                raise ValueError("هر مقطع Loft باید حداقل سه رأس متمایز داشته باشد.")
            polygon = self._MakePolygon()
            for x, y in profile:
                polygon.Add(self._Point(x, y, z))
            polygon.Close()
            if not polygon.IsDone():
                raise ValueError("ساخت یکی از مقاطع Loft ناموفق بود.")
            try:
                section_face = self._MakeFace(polygon.Wire()).Face()
            except Exception as exc:
                raise ValueError(f"مقطع Loft یک سطح بسته و معتبر تشکیل نمی‌دهد: {exc}") from exc
            if not self._Analyzer(section_face).IsValid():
                raise ValueError("یکی از مقاطع Loft خودتقاطع یا از نظر هندسی نامعتبر است.")
            builder.AddWire(polygon.Wire())

        try:
            builder.Build()
            if not builder.IsDone():
                raise ValueError("ساخت حجم Loft در هسته هندسی کامل نشد.")
            result = builder.Shape()
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(f"ساخت حجم Loft در هسته OCCT ناموفق بود: {exc}") from exc

        report = self.validate_shape(result)
        if not report["is_valid"] or report["solid_count"] != 1:
            details = " ".join(report["issues"]) or "Loft باید دقیقاً یک حجم بسته معتبر تولید کند."
            raise ValueError(f"خروجی Loft نامعتبر است: {details}")
        return self._accept_shape(result)

    @staticmethod
    def _plane_point(plane: str, x: float, y: float, offset: float):
        """Map sketch-local coordinates and a positive Pad-normal offset to XYZ."""
        if plane == "XY":
            return (x, y, offset)
        if plane == "XZ":
            return (x, -offset, y)
        if plane == "YZ":
            return (offset, x, y)
        raise ValueError("صفحه برش باید XY، XZ یا YZ باشد.")

    @staticmethod
    def _cut_direction(plane: str):
        return {"XY": (0.0, 0.0, -1.0),
                "XZ": (0.0, 1.0, 0.0),
                "YZ": (-1.0, 0.0, 0.0)}[plane]

    def cut_profile(self, base_shape, profile, top_offset: float, depth: float, plane: str = "XY"):
        """Cut a closed sketch profile inward from the Pad-normal face on any principal plane."""
        normalized = tuple((float(x), float(y)) for x, y in profile)
        if len(normalized) < 3 or depth <= 0 or plane not in ("XY", "XZ", "YZ"):
            raise ValueError("پروفایل، صفحه یا عمق Pocket معتبر نیست.")
        polygon = self._MakePolygon()
        for x, y in normalized:
            polygon.Add(self._Point(*self._plane_point(plane, x, y, float(top_offset))))
        polygon.Close()
        if not polygon.IsDone():
            raise ValueError("ساخت ابزار برش Pocket ناموفق بود.")
        face = self._MakeFace(polygon.Wire()).Face()
        direction = self._cut_direction(plane)
        tool_builder = self._MakePrism(face, self._Vector(*(v * float(depth) for v in direction)))
        if not tool_builder.IsDone():
            raise ValueError("ساخت حجم برش Pocket ناموفق بود.")
        cut = self._Cut(base_shape, tool_builder.Shape())
        result, _report = self._build_boolean(cut, "Pocket")
        return self._accept_cut_result(base_shape, result, "Pocket")

    def cut_cylinder(self, base_shape, radius: float, top_offset: float, depth: float,
                     center_x: float = 0.0, center_y: float = 0.0, plane: str = "XY"):
        """Cut a positioned cylindrical hole inward from any principal sketch plane."""
        if radius <= 0 or depth <= 0 or plane not in ("XY", "XZ", "YZ"):
            raise ValueError("شعاع، صفحه یا عمق سوراخ معتبر نیست.")
        origin = self._plane_point(plane, float(center_x), float(center_y), float(top_offset))
        # Build the circular cutting face from an exact OCCT circle and
        # extrude it along the inward direction. This uses the same proven
        # face/prism path as Pocket and avoids MakeCylinder builder failures
        # in the bundled OCP 8.0.1.1 Windows wheel.
        plane_frame = {
            "XY": ((0.0, 0.0, 1.0), (1.0, 0.0, 0.0)),
            "XZ": ((0.0, -1.0, 0.0), (1.0, 0.0, 0.0)),
            "YZ": ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
        }
        normal, x_direction = plane_frame[plane]
        circle_axis = self._Axis2(
            self._Point(*origin),
            self._Direction(*normal),
            self._Direction(*x_direction),
        )
        circle = self._Circle(circle_axis, float(radius))
        edge_builder = self._MakeEdge(circle)
        if not edge_builder.IsDone():
            raise ValueError("ساخت لبه دایره‌ای ابزار Hole ناموفق بود.")
        wire_builder = self._MakeWire(edge_builder.Edge())
        if not wire_builder.IsDone():
            raise ValueError("ساخت مرز بسته ابزار Hole ناموفق بود.")
        face_builder = self._MakeFace(wire_builder.Wire())
        if not face_builder.IsDone():
            raise ValueError("ساخت سطح دایره‌ای ابزار Hole ناموفق بود.")
        direction = self._cut_direction(plane)
        tool_builder = self._MakePrism(
            face_builder.Face(),
            self._Vector(*(component * float(depth) for component in direction)),
        )
        if not tool_builder.IsDone() or tool_builder.Shape().IsNull():
            raise ValueError("ساخت حجم برش استوانه‌ای Hole ناموفق بود.")
        cut = self._Cut(base_shape, tool_builder.Shape())
        result, _report = self._build_boolean(cut, "Hole")
        return self._accept_cut_result(base_shape, result, "Hole")

    def topology_catalog(self, shape, kind: str = "edge") -> list[dict]:
        """Describe actual OCCT faces or edges for viewport/property selection.

        References are deterministic for the current B-Rep revision. They are
        intentionally revision-local: callers must refresh the catalog after
        any operation that changes topology.
        """
        import hashlib

        if kind not in ("face", "edge"):
            raise ValueError("نوع انتخاب باید face یا edge باشد.")
        top_abs = self._TopAbsFace if kind == "face" else self._TopAbsEdge
        shape_map = self._IndexedShapeMap()
        self._MapShapes(shape, top_abs, shape_map)
        items = []
        for index in range(1, shape_map.Extent() + 1):
            subshape = shape_map.FindKey(index)
            props = self._GProps()
            if kind == "face":
                self._SurfaceProperties(subshape, props)
            else:
                self._LinearProperties(subshape, props)
            center = props.CentreOfMass()
            measure = abs(float(props.Mass()))
            coordinates = tuple(round(float(value), 6) for value in
                                (center.X(), center.Y(), center.Z()))
            fingerprint = f"{kind}:{measure:.6f}:{coordinates}"
            reference = hashlib.sha1(fingerprint.encode("ascii")).hexdigest()[:16]
            item = {
                "kind": kind,
                "index": index,
                "reference": reference,
                "center": coordinates,
                "measure": round(measure, 6),
            }
            if kind == "edge":
                # Sample the actual 3D curve, including curved edges, rather
                # than using its center of mass as a clickable target.
                edge = self._TopoDS.Edge(subshape)
                curve = self._CurveAdaptor(edge)
                first, last = float(curve.FirstParameter()), float(curve.LastParameter())
                if first == last:
                    samples = [center]
                else:
                    samples = []
                    for sample_index in range(25):
                        parameter = first + (last - first) * sample_index / 24
                        point = curve.Value(parameter)
                        samples.append((float(point.X()), float(point.Y()), float(point.Z())))
                item["points"] = samples
            else:
                # Store a per-face triangulation so face picking can test the
                # actual projected surface and resolve overlapping faces.
                face = self._TopoDS.Face(subshape)
                self._Mesh(face, 0.6, False, 0.5, True)
                location = self._Location()
                triangulation = self._Triangulation(face, location)
                points, triangles = [], []
                if triangulation is not None:
                    transform = location.Transformation()
                    for node_index in range(1, triangulation.NbNodes() + 1):
                        point = triangulation.Node(node_index)
                        point.Transform(transform)
                        points.append((float(point.X()), float(point.Y()), float(point.Z())))
                    for triangle_index in range(1, triangulation.NbTriangles() + 1):
                        a, b, c = triangulation.Triangle(triangle_index).Get()
                        triangles.append((a - 1, b - 1, c - 1))
                item["points"] = points
                item["triangles"] = triangles
            items.append(item)
        return items

    def _selected_edges(self, base_shape, edge_indices=None, edge_references=None):
        # MapShapes builds a unique topological map; Explorer alone repeats
        # shared edges once for each adjacent face.
        if edge_indices is not None and edge_references is not None:
            raise ValueError("انتخاب لبه باید با شماره یا شناسه انجام شود، نه هر دو.")
        edge_map = self._IndexedShapeMap()
        self._MapShapes(base_shape, self._TopAbsEdge, edge_map)
        edges = [self._TopoDS.Edge(edge_map.FindKey(index))
                 for index in range(1, edge_map.Extent() + 1)]
        if edge_references is not None:
            references = list(edge_references)
            if not references or any(not isinstance(value, str) or not value.strip() for value in references):
                raise ValueError("فهرست شناسه‌های لبه نامعتبر یا خالی است.")
            if len(set(references)) != len(references):
                raise ValueError("شناسه لبه تکراری است.")
            catalog = self.topology_catalog(base_shape, "edge")
            by_reference = {item["reference"]: item["index"] for item in catalog}
            missing = [reference for reference in references if reference not in by_reference]
            if missing:
                raise ValueError("شناسه یک یا چند لبه در نسخه فعلی هندسه پیدا نشد؛ انتخاب را دوباره انجام دهید.")
            indices = [by_reference[reference] for reference in references]
            return [edges[index - 1] for index in indices]
        if edge_indices is None:
            return edges
        indices = list(edge_indices)
        if not indices or any(not isinstance(i, int) or isinstance(i, bool) for i in indices):
            raise ValueError("فهرست شماره لبه‌ها باید شامل اعداد صحیح و غیرخالی باشد.")
        if len(set(indices)) != len(indices):
            raise ValueError("شماره لبه تکراری است.")
        if any(i < 1 or i > len(edges) for i in indices):
            raise ValueError(f"شماره لبه خارج از محدوده است؛ این قطعه {len(edges)} لبه دارد.")
        return [edges[i - 1] for i in indices]

    def fillet_edges(self, base_shape, radius: float, edge_indices=None, edge_references=None):
        """Apply a constant-radius fillet to selected 1-based edge indices."""
        if radius <= 0:
            raise ValueError("شعاع فیلت باید بزرگ‌تر از صفر باشد.")
        edges = self._selected_edges(base_shape, edge_indices, edge_references)
        if not edges:
            raise ValueError("لبه‌ای برای فیلت پیدا نشد.")
        try:
            builder = self._MakeFillet(base_shape)
            for edge in edges:
                builder.Add(float(radius), edge)
        except Exception as exc:
            raise ValueError(f"آماده‌سازی عملیات Fillet ناموفق بود: {exc}") from exc
        return self._build_feature(builder, base_shape, "Fillet")

    def chamfer_edges(self, base_shape, distance: float, edge_indices=None, edge_references=None):
        """Apply a symmetric distance chamfer to selected 1-based edge indices."""
        if distance <= 0:
            raise ValueError("فاصله پخ باید بزرگ‌تر از صفر باشد.")
        edges = self._selected_edges(base_shape, edge_indices, edge_references)
        if not edges:
            raise ValueError("لبه‌ای برای پخ پیدا نشد.")
        try:
            builder = self._MakeChamfer(base_shape)
            for edge in edges:
                builder.Add(float(distance), edge)
        except Exception as exc:
            raise ValueError(f"آماده‌سازی عملیات Chamfer ناموفق بود: {exc}") from exc
        return self._build_feature(builder, base_shape, "Chamfer")

    def circular_pattern(self, base_shape, count: int, angle_degrees: float = 360.0,
                         axis: str = "Z"):
        """Create a validated circular pattern around a principal global axis."""
        from math import isfinite, pi
        if isinstance(count, bool) or not isinstance(count, int) or not 2 <= count <= 100:
            raise ValueError("تعداد نمونه‌های الگوی دورانی باید بین ۲ تا ۱۰۰ باشد.")
        try:
            angle = float(angle_degrees)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("زاویه الگوی دورانی معتبر نیست.") from exc
        if not isfinite(angle) or not 0.0 < angle <= 360.0:
            raise ValueError("زاویه الگوی دورانی باید بزرگ‌تر از صفر و حداکثر ۳۶۰ درجه باشد.")
        directions = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}
        if axis not in directions:
            raise ValueError("محور الگوی دورانی باید X، Y یا Z باشد.")
        base_report = self.validate_shape(base_shape)
        if not base_report["is_valid"] or base_report["solid_count"] < 1:
            raise ValueError("بدنه پایه الگوی دورانی معتبر نیست.")
        result = base_shape
        rotation_axis = self._Axis(self._Point(0.0, 0.0, 0.0), self._Direction(*directions[axis]))
        step = angle * pi / 180.0 / count
        for index in range(1, count):
            transform = self._Transform3D()
            transform.SetRotation(rotation_axis, step * index)
            copy_builder = self._Transform(base_shape, transform, True)
            if not copy_builder.IsDone() or copy_builder.Shape().IsNull():
                raise ValueError("چرخش نمونه در الگوی دورانی ناموفق بود.")
            fuse = self._Fuse(result, copy_builder.Shape())
            fused_shape, _report = self._build_boolean(fuse, "Circular Pattern")
            report = self.validate_shape(fused_shape)
            if (not report["is_valid"] or report["solid_count"] < 1 or
                report["volume"] <= base_report["volume"] + max(1e-7, base_report["volume"] * 1e-9)):
                details = " ".join(report["issues"]) or "الگوی دورانی حجم جدید معتبری ایجاد نکرد."
                raise ValueError(f"خروجی الگوی دورانی نامعتبر است: {details}")
            result = self._accept_shape(fused_shape)
        return result

    def rectangular_pattern(self, base_shape, count_x: int, count_y: int,
                            spacing_x: float, spacing_y: float):
        """Create a validated two-direction rectangular pattern of exact solids."""
        from math import isfinite
        for label, count in (("X", count_x), ("Y", count_y)):
            if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 100:
                raise ValueError(f"تعداد نمونه‌های جهت {label} باید عدد صحیحی بین ۱ تا ۱۰۰ باشد.")
        if count_x * count_y < 2 or count_x * count_y > 100:
            raise ValueError("تعداد کل نمونه‌های الگوی مستطیلی باید بین ۲ تا ۱۰۰ باشد.")
        try:
            dx, dy = float(spacing_x), float(spacing_y)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("فاصله‌های الگوی مستطیلی معتبر نیستند.") from exc
        if not isfinite(dx) or not isfinite(dy):
            raise ValueError("فاصله‌های الگوی مستطیلی باید اعداد محدود باشند.")
        if (count_x > 1 and dx <= 0) or (count_y > 1 and dy <= 0):
            raise ValueError("فاصله هر جهت فعال باید بزرگ‌تر از صفر باشد.")
        base_report = self.validate_shape(base_shape)
        if not base_report["is_valid"] or base_report["solid_count"] < 1:
            raise ValueError("بدنه پایه الگوی مستطیلی معتبر نیست.")
        result = base_shape
        for ix in range(count_x):
            for iy in range(count_y):
                if ix == 0 and iy == 0:
                    continue
                transform = self._Transform3D()
                transform.SetTranslation(self._Vector(ix * dx, iy * dy, 0.0))
                copy_builder = self._Transform(base_shape, transform, True)
                if not copy_builder.IsDone() or copy_builder.Shape().IsNull():
                    raise ValueError("تکثیر نمونه در الگوی مستطیلی ناموفق بود.")
                fuse = self._Fuse(result, copy_builder.Shape())
                fused_shape, _report = self._build_boolean(fuse, "Rectangular Pattern")
                result = self._accept_fuse_result(
                    fused_shape, (result, copy_builder.Shape()), "Rectangular Pattern")
        final_report = self.validate_shape(result)
        if not final_report["is_valid"] or final_report["solid_count"] < 1:
            details = " ".join(final_report["issues"]) or "خروجی الگوی مستطیلی معتبر نیست."
            raise ValueError(f"خروجی الگوی مستطیلی نامعتبر است: {details}")
        return self._accept_shape(result)

    def linear_pattern(self, base_shape, count: int, spacing: float, axis: str = "X"):
        """Create a fused linear pattern along a selected global principal axis."""
        if count < 2 or count > 100 or not __import__("math").isfinite(float(spacing)) or spacing <= 0:
            raise ValueError("پارامترهای الگوی خطی معتبر نیستند.")
        directions = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}
        if axis not in directions:
            raise ValueError("محور الگوی خطی باید X، Y یا Z باشد.")
        direction = directions[axis]
        result = base_shape
        for index in range(1, int(count)):
            transform = self._Transform3D()
            transform.SetTranslation(self._Vector(*(float(index) * float(spacing) * component for component in direction)))
            copy = self._Transform(base_shape, transform, True)
            if not copy.IsDone() or copy.Shape().IsNull():
                raise ValueError("تکثیر هندسه در الگوی خطی ناموفق بود.")
            fuse = self._Fuse(result, copy.Shape())
            fused_shape, _report = self._build_boolean(fuse, "Linear Pattern")
            result = self._accept_fuse_result(
                fused_shape, (result, copy.Shape()), "Linear Pattern")
        return result

    def mirror(self, base_shape, plane: str = "YZ", offset: float = 0.0):
        """Mirror and fuse a solid across an offset principal plane."""
        normals = {
            "XY": (0.0, 0.0, 1.0),
            "XZ": (0.0, 1.0, 0.0),
            "YZ": (1.0, 0.0, 0.0),
        }
        if plane not in normals or not __import__("math").isfinite(float(offset)):
            raise ValueError("صفحه یا فاصله Mirror معتبر نیست.")
        normal = normals[plane]
        origin = tuple(float(offset) * component for component in normal)
        transform = self._Transform3D()
        mirror_plane = self._Axis2(self._Point(*origin), self._Direction(*normal))
        transform.SetMirror(mirror_plane)
        mirrored = self._Transform(base_shape, transform, True)
        if not mirrored.IsDone() or mirrored.Shape().IsNull():
            raise ValueError("تبدیل آینه‌ای هندسه ناموفق بود.")
        fuse = self._Fuse(base_shape, mirrored.Shape())
        fused_shape, _report = self._build_boolean(fuse, "Mirror")
        return self._accept_fuse_result(
            fused_shape, (base_shape, mirrored.Shape()), "Mirror")

    def mirror_yz(self, base_shape):
        """Backward-compatible YZ mirror."""
        return self.mirror(base_shape, "YZ", 0.0)

    def rebuild_document(self, document):
        """Rebuild exact shapes from native parametric features."""
        self.clear_cache()
        self.last_rebuild_body_sources = []
        by_id = {}
        for feature in document.features:
            if not feature.visible:
                continue
            if feature.kind == "imported_step":
                try:
                    compressed = base64.b64decode(
                        feature.parameters["compressed_data"], validate=True
                    )
                    step_bytes = gzip.decompress(compressed)
                    if not step_bytes:
                        raise ValueError("محتوای فایل STEP خالی است.")
                    with tempfile.NamedTemporaryFile(suffix=".step", delete=False) as handle:
                        handle.write(step_bytes)
                        temporary_path = Path(handle.name)
                    try:
                        imported_solids = self.import_step(temporary_path)
                    finally:
                        temporary_path.unlink(missing_ok=True)
                except Exception as exc:
                    raise ValueError(f"بازیابی بدنه واردشده STEP ناموفق بود: {exc}") from exc
                by_id[feature.id] = imported_solids
            if feature.kind == "imported_mesh":
                try:
                    compressed = base64.b64decode(feature.parameters["compressed_data"], validate=True)
                    mesh_bytes = gzip.decompress(compressed)
                    if not mesh_bytes:
                        raise ValueError("محتوای فایل مش خالی است.")
                    suffix = feature.parameters.get("format", "").lower()
                    if suffix not in ("stl", "obj"):
                        raise ValueError("قالب مش ذخیره‌شده پشتیبانی نمی‌شود.")
                    with tempfile.NamedTemporaryFile(suffix="." + suffix, delete=False) as handle:
                        handle.write(mesh_bytes)
                        temporary_path = Path(handle.name)
                    try:
                        imported_mesh = self.import_stl(temporary_path) if suffix == "stl" else self.import_obj(temporary_path)
                    finally:
                        temporary_path.unlink(missing_ok=True)
                except Exception as exc:
                    raise ValueError(f"بازیابی مش واردشده ناموفق بود: {exc}") from exc
                by_id[feature.id] = imported_mesh
            if feature.kind == "imported_iges":
                try:
                    compressed = base64.b64decode(
                        feature.parameters["compressed_data"], validate=True
                    )
                    iges_bytes = gzip.decompress(compressed)
                    if not iges_bytes:
                        raise ValueError("محتوای فایل IGES خالی است.")
                    with tempfile.NamedTemporaryFile(suffix=".iges", delete=False) as handle:
                        handle.write(iges_bytes)
                        temporary_path = Path(handle.name)
                    try:
                        imported_solids = self.import_iges(temporary_path)
                    finally:
                        temporary_path.unlink(missing_ok=True)
                except Exception as exc:
                    raise ValueError(f"بازیابی بدنه واردشده IGES ناموفق بود: {exc}") from exc
                by_id[feature.id] = imported_solids
            if feature.kind == "box":
                # Material metadata belongs to the document/report layer, not
                # to the geometric box constructor.
                geometry_parameters = {
                    key: value for key, value in feature.parameters.items()
                    if key not in ("material", "density_kg_m3")
                }
                self.create_box(**geometry_parameters)
                by_id[feature.id] = self.shapes[-1]
            elif feature.kind == "extrude":
                extruded_shape = self.extrude_profile(
                    feature.profile, feature.parameters["z"],
                    feature.parameters.get("plane", "XY"))
                if feature.target_id is None:
                    by_id[feature.id] = self.shapes[-1]
                else:
                    base = by_id.get(feature.target_id)
                    if base is None:
                        raise ValueError("حجم پایه Pad در تاریخچه پیدا نشد.")
                    body_index = feature.parameters.get("target_body_index", 0)
                    if isinstance(body_index, bool) or not isinstance(body_index, int) or body_index < 0:
                        raise ValueError("شماره بدنه هدف Pad نامعتبر است.")
                    if isinstance(base, list):
                        if body_index >= len(base):
                            raise ValueError("بدنه هدف Pad در مجموعه STEP پیدا نشد.")
                        target_shape = base[body_index]
                    else:
                        if body_index != 0:
                            raise ValueError("شماره بدنه هدف برای این حجم نامعتبر است.")
                        target_shape = base
                    fuse = self._Fuse(target_shape, self._shape_cache[
                        ("extrude", tuple((float(x), float(y)) for x, y in feature.profile),
                         float(feature.parameters["z"]), feature.parameters.get("plane", "XY"))])
                    fused_shape, _report = self._build_boolean(fuse, "Pad")
                    changed_shape = self._accept_fuse_result(
                        fused_shape, (target_shape,), "Pad")
                    if isinstance(base, list):
                        updated_bodies = list(base)
                        updated_bodies[body_index] = changed_shape
                        by_id[feature.id] = updated_bodies
                    else:
                        by_id[feature.id] = changed_shape
            elif feature.kind == "revolve":
                revolved_shape = self.revolve_profile(
                    feature.profile, feature.parameters["axis_x"],
                    feature.parameters["angle"], feature.parameters.get("plane", "XY"))
                if feature.target_id is None:
                    by_id[feature.id] = revolved_shape
                else:
                    base = by_id.get(feature.target_id)
                    if base is None:
                        raise ValueError("حجم پایه عملیات Revolve در تاریخچه پیدا نشد.")
                    body_index = feature.parameters.get("target_body_index", 0)
                    if isinstance(body_index, bool) or not isinstance(body_index, int) or body_index < 0:
                        raise ValueError("شماره بدنه هدف برای Revolve نامعتبر است.")
                    if isinstance(base, list):
                        if body_index >= len(base):
                            raise ValueError("بدنه هدف Revolve در مجموعه STEP پیدا نشد.")
                        target_shape = base[body_index]
                    else:
                        if body_index != 0:
                            raise ValueError("شماره بدنه هدف برای این حجم نامعتبر است.")
                        target_shape = base
                    fuse = self._Fuse(target_shape, revolved_shape)
                    fused_shape, _report = self._build_boolean(fuse, "Revolve")
                    changed_shape = self._accept_fuse_result(
                        fused_shape, (target_shape, revolved_shape), "Revolve")
                    if isinstance(base, list):
                        updated_bodies = list(base)
                        updated_bodies[body_index] = changed_shape
                        by_id[feature.id] = updated_bodies
                    else:
                        by_id[feature.id] = changed_shape
            elif feature.kind == "loft":
                loft_shape = self.loft_profiles(feature.parameters["sections"], feature.parameters["heights"])
                if feature.target_id is None:
                    by_id[feature.id] = loft_shape
                else:
                    base = by_id.get(feature.target_id)
                    if base is None:
                        raise ValueError("حجم پایه عملیات Loft در تاریخچه پیدا نشد.")
                    body_index = feature.parameters.get("target_body_index", 0)
                    if isinstance(body_index, bool) or not isinstance(body_index, int) or body_index < 0:
                        raise ValueError("شماره بدنه هدف برای Loft نامعتبر است.")
                    if isinstance(base, list):
                        if body_index >= len(base):
                            raise ValueError("بدنه هدف Loft در مجموعه STEP پیدا نشد.")
                        target_shape = base[body_index]
                    else:
                        if body_index != 0:
                            raise ValueError("شماره بدنه هدف برای این حجم نامعتبر است.")
                        target_shape = base
                    fuse = self._Fuse(target_shape, loft_shape)
                    fused_shape, _report = self._build_boolean(fuse, "Loft")
                    changed_shape = self._accept_fuse_result(
                        fused_shape, (target_shape, loft_shape), "Loft")
                    if isinstance(base, list):
                        updated_bodies = list(base)
                        updated_bodies[body_index] = changed_shape
                        by_id[feature.id] = updated_bodies
                    else:
                        by_id[feature.id] = changed_shape
            elif feature.kind in ("pocket", "hole", "fillet", "chamfer", "linear_pattern", "circular_pattern", "rectangular_pattern", "mirror"):
                base = by_id.get(feature.target_id)
                if base is None:
                    raise ValueError("حجم پایه عملیات در تاریخچه پیدا نشد.")
                body_index = feature.parameters.get("target_body_index", 0)
                if isinstance(body_index, bool) or not isinstance(body_index, int) or body_index < 0:
                    raise ValueError("شماره بدنه هدف برای عملیات بدنه نامعتبر است.")
                if isinstance(base, list):
                    if body_index >= len(base):
                        raise ValueError("بدنه هدف در مجموعه STEP پیدا نشد.")
                    target_shape = base[body_index]
                else:
                    if body_index != 0:
                        raise ValueError("شماره بدنه هدف برای این حجم نامعتبر است.")
                    target_shape = base
                if feature.kind == "fillet":
                    changed_shape = self.fillet_edges(
                        target_shape, feature.parameters["radius"],
                        feature.parameters.get("edge_indices"),
                        feature.parameters.get("edge_references"))
                elif feature.kind == "chamfer":
                    changed_shape = self.chamfer_edges(
                        target_shape, feature.parameters["distance"],
                        feature.parameters.get("edge_indices"),
                        feature.parameters.get("edge_references"))
                elif feature.kind == "linear_pattern":
                    changed_shape = self.linear_pattern(
                        target_shape, int(feature.parameters["count"]),
                        feature.parameters["spacing"],
                        feature.parameters.get("axis", "X"))
                elif feature.kind == "circular_pattern":
                    changed_shape = self.circular_pattern(
                        target_shape, int(feature.parameters["count"]),
                        feature.parameters["angle_degrees"], feature.parameters.get("axis", "Z"))
                elif feature.kind == "rectangular_pattern":
                    changed_shape = self.rectangular_pattern(
                        target_shape, int(feature.parameters["count_x"]),
                        int(feature.parameters["count_y"]), feature.parameters["spacing_x"],
                        feature.parameters["spacing_y"])
                elif feature.kind == "mirror":
                    changed_shape = self.mirror(
                        target_shape, feature.parameters.get("plane", "YZ"),
                        feature.parameters.get("offset", 0.0))
                elif feature.kind == "pocket":
                    top_offset = float(feature.parameters.get("base_top_offset", feature.parameters["base_top_z"]))
                    changed_shape = self.cut_profile(
                        target_shape, feature.profile, top_offset, feature.parameters["z"],
                        feature.parameters.get("plane", "XY"))
                else:
                    top_offset = float(feature.parameters.get("base_top_offset", feature.parameters["base_top_z"]))
                    changed_shape = self.cut_cylinder(
                        target_shape, feature.parameters["x"], top_offset, feature.parameters["z"],
                        feature.parameters.get("center_x", 0.0),
                        feature.parameters.get("center_y", 0.0),
                        feature.parameters.get("plane", "XY"))
                if isinstance(base, list):
                    updated_bodies = list(base)
                    updated_bodies[body_index] = changed_shape
                    by_id[feature.id] = updated_bodies
                else:
                    by_id[feature.id] = changed_shape
        consumed = {f.target_id for f in document.features
                    if ((f.kind in ("pocket", "hole", "fillet", "chamfer", "linear_pattern", "circular_pattern", "rectangular_pattern", "mirror") or
                         (f.kind in ("revolve", "extrude", "loft") and f.target_id is not None)) and f.visible)}
        result_shapes = []
        body_sources = []
        for feature in document.features:
            if not feature.visible or feature.id not in by_id or feature.id in consumed:
                continue
            value = by_id[feature.id]
            if isinstance(value, list):
                for body_index, shape in enumerate(value):
                    result_shapes.append(shape)
                    body_sources.append({"feature_id": feature.id, "body_index": body_index})
            elif feature.kind in ("box", "extrude", "revolve", "loft", "pocket", "hole",
                                  "fillet", "chamfer", "linear_pattern", "circular_pattern",
                                  "rectangular_pattern", "mirror"):
                result_shapes.append(value)
                body_sources.append({"feature_id": feature.id, "body_index": 0})
        self.last_rebuild_body_sources = body_sources
        return result_shapes


    def diagnose_rebuild(self, document) -> dict:
        """Locate the first feature whose exact-geometry rebuild fails.

        History references are checked first. If structural validation passes,
        prefix rebuilds are used with binary search to identify the earliest
        failing feature without changing the document itself.
        """
        history_validator = getattr(document, "validate_history", None)
        if callable(history_validator):
            history = history_validator()
            if not history.get("is_valid", False):
                return {
                    "is_valid": False,
                    "status": "invalid_history",
                    "feature_count": len(document.features),
                    "rebuilt_feature_count": 0,
                    "failed_feature": None,
                    "message": "ساختار تاریخچه پیش از بازسازی نامعتبر است.",
                    "history_issues": history.get("issues", []),
                }

        features = list(document.features)
        count = len(features)
        if not count:
            return {
                "is_valid": True, "status": "success", "feature_count": 0,
                "rebuilt_feature_count": 0, "failed_feature": None,
                "message": "تاریخچه خالی است؛ بازسازی لازم نیست.",
                "history_issues": [],
            }

        from types import SimpleNamespace

        def rebuild_prefix(end):
            return self.rebuild_document(SimpleNamespace(features=features[:end]))

        try:
            rebuild_prefix(count)
            return {
                "is_valid": True, "status": "success",
                "feature_count": count, "rebuilt_feature_count": count,
                "failed_feature": None,
                "message": "تمام ویژگی‌ها با موفقیت بازسازی شدند.",
                "history_issues": [],
            }
        except Exception as full_error:
            failure_message = str(full_error)

        low, high = 1, count
        while low < high:
            middle = (low + high) // 2
            try:
                rebuild_prefix(middle)
                low = middle + 1
            except Exception:
                high = middle

        failed = features[low - 1]
        return {
            "is_valid": False,
            "status": "rebuild_failed",
            "feature_count": count,
            "rebuilt_feature_count": low - 1,
            "failed_feature": {
                "feature_id": str(getattr(failed, "id", "")),
                "feature_name": str(getattr(failed, "name", "ویژگی ناشناس")),
                "kind": str(getattr(failed, "kind", "")),
                "index": low - 1,
            },
            "message": failure_message,
            "history_issues": [],
        }

    def tessellate(self, shape, linear_deflection: float = 0.6):
        """Convert an exact B-Rep into a lightweight triangle mesh for the viewport."""
        if shape.IsNull():
            return [], []
        self._Mesh(shape, float(linear_deflection), False, 0.5, True)
        vertices = []
        triangles = []
        explorer = self._Explorer(shape, self._TopAbsFace)
        while explorer.More():
            # OCP 8 exposes down-casting as TopoDS.Face(), not Face_s().
            face = self._TopoDS.Face(explorer.Current())
            location = self._Location()
            triangulation = self._Triangulation(face, location)
            if triangulation is not None:
                offset = len(vertices)
                transform = location.Transformation()
                for index in range(1, triangulation.NbNodes() + 1):
                    point = triangulation.Node(index)
                    point.Transform(transform)
                    vertices.append((point.X(), point.Y(), point.Z()))
                reversed_face = face.Orientation() == self._TopAbsReversed
                for index in range(1, triangulation.NbTriangles() + 1):
                    a, b, c = triangulation.Triangle(index).Get()
                    if reversed_face:
                        triangles.append((offset + a - 1, offset + c - 1, offset + b - 1))
                    else:
                        triangles.append((offset + a - 1, offset + b - 1, offset + c - 1))
            explorer.Next()
        if not vertices or not triangles:
            raise ValueError("تبدیل حجم دقیق به مش نمایشی ناموفق بود.")
        return vertices, triangles

    def _mesh_triangles_to_compound(self, vertices, triangles):
        """Build a displayable faceted compound; it is deliberately not a Solid."""
        from math import isfinite
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace
        from OCP.gp import gp_Pnt
        compound = self._Compound()
        builder = self._BRepBuilder()
        builder.MakeCompound(compound)
        added = 0
        for tri in triangles:
            points = [vertices[index] for index in tri]
            ux, uy, uz = (points[1][i] - points[0][i] for i in range(3))
            vx, vy, vz = (points[2][i] - points[0][i] for i in range(3))
            cross = (uy*vz-uz*vy, uz*vx-ux*vz, ux*vy-uy*vx)
            if sum(value*value for value in cross) <= 1.0e-20:
                continue
            polygon = BRepBuilderAPI_MakePolygon()
            for point in points:
                polygon.Add(gp_Pnt(*point))
            polygon.Close()
            if not polygon.IsDone():
                continue
            face = BRepBuilderAPI_MakeFace(polygon.Wire())
            if face.IsDone():
                builder.Add(compound, face.Face())
                added += 1
        if added == 0:
            raise ValueError("فایل مش فاقد مثلث معتبر قابل نمایش است.")
        return compound

    def import_obj(self, path: str | Path):
        """Import Wavefront OBJ vertices/faces as a faceted, non-parametric mesh."""
        from math import isfinite
        target = Path(path)
        if not target.is_file() or target.stat().st_size == 0:
            raise ValueError("فایل OBJ وجود ندارد یا خالی است.")
        vertices, triangles = [], []
        try:
            with target.open("r", encoding="utf-8-sig", errors="strict") as source:
                for line_number, raw in enumerate(source, 1):
                    fields = raw.strip().split()
                    if not fields or fields[0].startswith("#"):
                        continue
                    if fields[0] == "v":
                        if len(fields) < 4:
                            raise ValueError(f"رأس OBJ در خط {line_number} ناقص است.")
                        point = tuple(float(value) for value in fields[1:4])
                        if not all(isfinite(value) for value in point):
                            raise ValueError(f"مختصات OBJ در خط {line_number} نامعتبر است.")
                        vertices.append(point)
                    elif fields[0] == "f":
                        if len(fields) < 4:
                            raise ValueError(f"وجه OBJ در خط {line_number} کمتر از سه رأس دارد.")
                        indices = []
                        for token in fields[1:]:
                            raw_index = int(token.split("/")[0])
                            index = raw_index - 1 if raw_index > 0 else len(vertices) + raw_index
                            if index < 0 or index >= len(vertices):
                                raise ValueError(f"ارجاع رأس OBJ در خط {line_number} خارج از محدوده است.")
                            indices.append(index)
                        for offset in range(1, len(indices) - 1):
                            triangles.append((indices[0], indices[offset], indices[offset + 1]))
                    if len(triangles) > 2_000_000:
                        raise ValueError("تعداد مثلث‌های OBJ از حد مجاز واردکردن بیشتر است.")
        except (UnicodeError, OSError, ValueError) as exc:
            raise ValueError(f"خواندن مش OBJ ناموفق بود: {exc}") from exc
        if not vertices or not triangles:
            raise ValueError("فایل OBJ فاقد رأس یا وجه قابل استفاده است.")
        shape = self._mesh_triangles_to_compound(vertices, triangles)
        self.shapes.append(shape)
        return [shape]

    def import_stl(self, path: str | Path):
        """Read binary or ASCII STL and build a faceted, non-parametric compound."""
        import struct
        from math import isfinite
        target = Path(path)
        if not target.is_file() or target.stat().st_size == 0:
            raise ValueError("فایل STL وجود ندارد یا خالی است.")
        data = target.read_bytes()
        vertices, triangles = [], []
        # Binary STL is identified by its exact record length, not by the
        # header (which is allowed to begin with the word 'solid').
        binary_count = struct.unpack("<I", data[80:84])[0] if len(data) >= 84 else -1
        if binary_count >= 0 and len(data) == 84 + 50 * binary_count:
            offset = 84
            for _ in range(binary_count):
                values = struct.unpack("<12fH", data[offset:offset + 50])
                points = [tuple(float(v) for v in values[i:i + 3])
                          for i in (3, 6, 9)]
                if not all(isfinite(v) for point in points for v in point):
                    raise ValueError("فایل STL دارای مختصات نامعتبر است.")
                base = len(vertices)
                vertices.extend(points)
                triangles.append((base, base + 1, base + 2))
                offset += 50
        else:
            try:
                text = data.decode("ascii")
                current = []
                for raw in text.splitlines():
                    fields = raw.strip().split()
                    if fields and fields[0].lower() == "vertex":
                        if len(fields) != 4:
                            raise ValueError("تعریف رأس در فایل STL ناقص است.")
                        point = tuple(float(v) for v in fields[1:4])
                        if not all(isfinite(v) for v in point):
                            raise ValueError("فایل STL دارای مختصات نامعتبر است.")
                        current.append(point)
                        if len(current) == 3:
                            base = len(vertices)
                            vertices.extend(current)
                            triangles.append((base, base + 1, base + 2))
                            current = []
                if current:
                    raise ValueError("تعداد رأس‌های یک وجه STL باید سه‌تا باشد.")
            except (UnicodeError, ValueError) as exc:
                raise ValueError(f"خواندن فایل STL ناموفق بود: {exc}") from exc
        if not triangles:
            raise ValueError("فایل STL فاقد مثلث معتبر قابل واردکردن است.")
        if len(triangles) > 2_000_000:
            raise ValueError("تعداد مثلث‌های STL از حد مجاز واردکردن بیشتر است.")
        shape = self._mesh_triangles_to_compound(vertices, triangles)
        self.shapes.append(shape)
        return [shape]

    def import_step(self, path: str | Path):
        """Read a STEP file and return every valid solid as a separate body."""
        target = Path(path)
        if not target.is_file() or target.stat().st_size == 0:
            raise ValueError("فایل STEP وجود ندارد یا خالی است.")

        reader = self._StepReader()
        try:
            status = reader.ReadFile(str(target))
            if status != self._StepDone:
                raise ValueError("فایل ورودی قالب STEP معتبر یا قابل خواندن نیست.")
            transferred = reader.TransferRoots()
            if transferred <= 0:
                raise ValueError("هیچ هندسه‌ای از فایل STEP بازیابی نشد.")
            imported = reader.OneShape()
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(f"خواندن فایل STEP در هسته OCCT ناموفق بود: {exc}") from exc

        if imported is None or imported.IsNull():
            raise ValueError("فایل STEP هندسه قابل استفاده‌ای ندارد.")

        solids = []
        explorer = self._Explorer(imported, self._TopAbsSolid)
        while explorer.More():
            solid = explorer.Current()
            report = self.validate_shape(solid)
            if not report["is_valid"] or report["solid_count"] != 1:
                details = " ".join(report["issues"]) or "حجم واردشده معتبر نیست."
                raise ValueError(f"یکی از حجم‌های فایل STEP نامعتبر است: {details}")
            solids.append(solid)
            explorer.Next()

        if not solids:
            raise ValueError("فایل STEP فاقد حجم بسته قابل واردکردن است.")

        self.shapes.extend(solids)
        return solids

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

    def import_iges(self, path: str | Path):
        """Read an IGES file and return each valid solid as a separate body."""
        target = Path(path)
        if not target.is_file() or target.stat().st_size == 0:
            raise ValueError("فایل IGES وجود ندارد یا خالی است.")
        reader = self._IGESReader()
        try:
            status = reader.ReadFile(str(target))
            if status != self._StepDone:
                raise ValueError("فایل ورودی قالب IGES معتبر یا قابل خواندن نیست.")
            transferred = reader.TransferRoots()
            if transferred <= 0:
                raise ValueError("هیچ هندسه‌ای از فایل IGES بازیابی نشد.")
            imported = reader.OneShape()
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(f"خواندن فایل IGES در هسته OCCT ناموفق بود: {exc}") from exc
        if imported is None or imported.IsNull():
            raise ValueError("فایل IGES هندسه قابل استفاده‌ای ندارد.")
        solids = []
        explorer = self._Explorer(imported, self._TopAbsSolid)
        while explorer.More():
            solid = explorer.Current()
            report = self.validate_shape(solid)
            if not report["is_valid"] or report["solid_count"] != 1:
                details = " ".join(report["issues"]) or "حجم واردشده معتبر نیست."
                raise ValueError(f"یکی از حجم‌های فایل IGES نامعتبر است: {details}")
            solids.append(solid)
            explorer.Next()

        # IGES translators may return a closed shell instead of wrapping it
        # in a Solid. Promote only topologically closed shells; never invent a
        # volume from open surface geometry.
        if not solids:
            from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeSolid
            shells = self._Explorer(imported, self._TopAbsShell)
            while shells.More():
                shell = shells.Current()
                if shell.Closed():
                    builder = BRepBuilderAPI_MakeSolid(shell)
                    if builder.IsDone():
                        solid = builder.Solid()
                        report = self.validate_shape(solid)
                        if report["is_valid"] and report["solid_count"] == 1:
                            solids.append(solid)
                shells.Next()

        if not solids:
            raise ValueError("فایل IGES فاقد حجم بسته قابل واردکردن است.")
        self.shapes.extend(solids)
        return solids

    def export_iges(self, document, path: str | Path):
        """Export exact rebuilt B-Rep solids to the neutral IGES format."""
        shapes = self.rebuild_document(document)
        if not shapes:
            raise ValueError("پروژه هیچ حجم قابل خروجی ندارد.")
        # Mode 1 writes IGES B-Rep entities; mode 0 exports faces only.
        writer = self._IGESWriter("MM", 1)
        for shape in shapes:
            if not writer.AddShape(shape):
                raise RuntimeError("افزودن هندسه به خروجی IGES ناموفق بود.")
        writer.ComputeModel()
        target = Path(path)
        if not writer.Write(str(target)):
            raise RuntimeError("نوشتن فایل IGES ناموفق بود.")
        if not target.is_file() or target.stat().st_size == 0:
            raise RuntimeError("فایل IGES ساخته نشد یا خالی است.")
        return str(target)

    def _export_faceted_mesh(self, document, path: str | Path, file_format: str):
        """Export a triangulated representation to ASCII STL or Wavefront OBJ."""
        shapes = self.rebuild_document(document)
        if not shapes:
            raise ValueError("پروژه هیچ حجم قابل خروجی ندارد.")
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        vertices = []
        triangles = []
        for shape in shapes:
            mesh_vertices, mesh_triangles = self.tessellate(shape, 0.25)
            offset = len(vertices)
            vertices.extend(mesh_vertices)
            triangles.extend(tuple(offset + int(index) for index in tri)
                             for tri in mesh_triangles)
        if not vertices or not triangles:
            raise ValueError("تبدیل مدل به مش برای خروجی ناموفق بود.")
        with target.open("w", encoding="ascii", newline="\n") as output:
            if file_format == "obj":
                output.write("# EBRA CAD Wavefront OBJ export; units: mm\n")
                for x, y, z in vertices:
                    output.write(f"v {x:.9g} {y:.9g} {z:.9g}\n")
                for a, b, c in triangles:
                    output.write(f"f {a+1} {b+1} {c+1}\n")
            elif file_format == "stl":
                output.write("solid ebra_cad\n")
                for a, b, c in triangles:
                    p1, p2, p3 = vertices[a], vertices[b], vertices[c]
                    ux, uy, uz = (p2[i] - p1[i] for i in range(3))
                    vx, vy, vz = (p3[i] - p1[i] for i in range(3))
                    nx, ny, nz = (uy*vz-uz*vy, uz*vx-ux*vz, ux*vy-uy*vx)
                    length = (nx*nx + ny*ny + nz*nz) ** 0.5
                    if length:
                        nx, ny, nz = nx/length, ny/length, nz/length
                    output.write(f" facet normal {nx:.9g} {ny:.9g} {nz:.9g}\n  outer loop\n")
                    for index in (a, b, c):
                        x, y, z = vertices[index]
                        output.write(f"   vertex {x:.9g} {y:.9g} {z:.9g}\n")
                    output.write("  endloop\n endfacet\n")
                output.write("endsolid ebra_cad\n")
            else:
                raise ValueError("فرمت مش برای خروجی پشتیبانی نمی‌شود.")
        if not target.is_file() or target.stat().st_size == 0:
            raise RuntimeError(f"فایل {file_format.upper()} ساخته نشد یا خالی است.")
        return str(target)

    def export_stl(self, document, path: str | Path):
        return self._export_faceted_mesh(document, path, "stl")

    def export_obj(self, document, path: str | Path):
        return self._export_faceted_mesh(document, path, "obj")


def create_kernel() -> GeometryKernel:
    """Prefer the exact OCCT backend; keep a graceful preview fallback."""
    try:
        return OpenCascadeKernel()
    except ImportError:
        return PreviewMeshKernel()
