"""Native parametric document model for FarsiCAD."""
from __future__ import annotations
import base64
import gzip
import json
import os
import tempfile
import math
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

@dataclass
class Feature:
    id: str
    kind: str
    name: str
    parameters: dict[str, Any]
    visible: bool = True
    source_id: str | None = None
    profile: list[tuple[float, float]] | None = None
    target_id: str | None = None
    constraints: list[dict[str, Any]] = field(default_factory=list)


def _loft_profile(sketch: Feature, samples_per_edge: int = 8, sample_rectangle: bool = True) -> list[tuple[float, float]]:
    """Return a consistently sampled 32-point XY profile for Loft sections."""
    params = sketch.parameters
    cx, cy = float(params.get("center_x", 0.0)), float(params.get("center_y", 0.0))
    if sketch.kind == "sketch_circle":
        radius, count = float(params["x"]), samples_per_edge * 4
        return [(cx + radius * math.cos(2.0 * math.pi * i / count), cy + radius * math.sin(2.0 * math.pi * i / count)) for i in range(count)]
    if sketch.kind == "sketch_rectangle":
        width, height = float(params["x"]), float(params["y"])
        corners = [(cx-width/2, cy-height/2), (cx+width/2, cy-height/2), (cx+width/2, cy+height/2), (cx-width/2, cy+height/2)]
        if not sample_rectangle:
            return corners
        points = []
        for index, start in enumerate(corners):
            end = corners[(index + 1) % len(corners)]
            for step in range(samples_per_edge):
                t = step / samples_per_edge
                points.append((start[0] + (end[0]-start[0])*t, start[1] + (end[1]-start[1])*t))
        return points
    raise ValueError("نوع اسکچ برای Loft پشتیبانی نمی‌شود.")

def _feature_from_dict(data: dict[str, Any]) -> Feature:
    """Restore JSON arrays to the model's canonical tuple-based profile."""
    values = dict(data)
    profile = values.get("profile")
    if profile is not None:
        values["profile"] = [(float(point[0]), float(point[1])) for point in profile]
    return Feature(**values)

class Document:
    FORMAT = "FarsiCAD"
    VERSION = 1

    def __init__(self, name: str = "قطعه جدید"):
        self.name = name
        self.features: list[Feature] = []
        self._undo: list[dict[str, Any]] = []
        self._redo: list[dict[str, Any]] = []
        self.file_path: str | None = None

    def _state(self) -> dict[str, Any]:
        return {"name": self.name, "features": [asdict(f) for f in self.features]}

    def _checkpoint(self) -> None:
        self._undo.append(self._state())
        if len(self._undo) > 100:
            self._undo.pop(0)
        self._redo.clear()

    def add_imported_step(self, path: str | Path) -> Feature:
        """Embed a STEP source in the document so imported bodies remain portable."""
        source = Path(path)
        if not source.is_file() or source.stat().st_size == 0:
            raise ValueError("فایل STEP وجود ندارد یا خالی است.")
        try:
            compressed = gzip.compress(source.read_bytes(), compresslevel=6, mtime=0)
            encoded = base64.b64encode(compressed).decode("ascii")
        except OSError as exc:
            raise ValueError(f"خواندن فایل STEP ناموفق بود: {exc}") from exc
        self._checkpoint()
        feature = Feature(
            f"feature-{uuid.uuid4().hex[:12]}",
            "imported_step",
            f"واردکردن STEP: {source.name}",
            {"file_name": source.name, "compressed_data": encoded},
        )
        self.features.append(feature)
        return feature

    def add_imported_iges(self, path: str | Path) -> Feature:
        """Embed an IGES source in the document so imported bodies remain portable."""
        source = Path(path)
        if not source.is_file() or source.stat().st_size == 0:
            raise ValueError("فایل IGES وجود ندارد یا خالی است.")
        try:
            compressed = gzip.compress(source.read_bytes(), compresslevel=6, mtime=0)
            encoded = base64.b64encode(compressed).decode("ascii")
        except OSError as exc:
            raise ValueError(f"خواندن فایل IGES ناموفق بود: {exc}") from exc
        self._checkpoint()
        feature = Feature(
            f"feature-{uuid.uuid4().hex[:12]}",
            "imported_iges",
            f"واردکردن IGES: {source.name}",
            {"file_name": source.name, "compressed_data": encoded},
        )
        self.features.append(feature)
        return feature

    def add_imported_mesh(self, path: str | Path, file_format: str) -> Feature:
        """Embed an STL/OBJ mesh source; imported meshes are not parametric solids."""
        source = Path(path)
        file_format = str(file_format).lower().lstrip(".")
        if file_format not in ("stl", "obj"):
            raise ValueError("فقط فایل‌های STL و OBJ برای ورود مش پشتیبانی می‌شوند.")
        if not source.is_file() or source.stat().st_size == 0:
            raise ValueError(f"فایل {file_format.upper()} وجود ندارد یا خالی است.")
        try:
            compressed = gzip.compress(source.read_bytes(), compresslevel=6, mtime=0)
            encoded = base64.b64encode(compressed).decode("ascii")
        except OSError as exc:
            raise ValueError(f"خواندن فایل {file_format.upper()} ناموفق بود: {exc}") from exc
        self._checkpoint()
        feature = Feature(
            f"feature-{uuid.uuid4().hex[:12]}",
            "imported_mesh",
            f"واردکردن مش {file_format.upper()}: {source.name}",
            {"file_name": source.name, "format": file_format, "compressed_data": encoded},
        )
        self.features.append(feature)
        return feature

    def add_box(self, x: float, y: float, z: float) -> Feature:
        if min(x, y, z) <= 0:
            raise ValueError("ابعاد باید بزرگ‌تر از صفر باشند.")
        self._checkpoint()
        feature = Feature(f"feature-{uuid.uuid4().hex[:12]}", "box",
                          f"مکعب مستطیل {len(self.features)+1}",
                          {"x": float(x), "y": float(y), "z": float(z)})
        self.features.append(feature)
        return feature

    def add_sketch_rectangle(self, width: float, height: float, center_x: float = 0.0, center_y: float = 0.0, plane: str = "XY", elevation: float = 0.0) -> Feature:
        if width <= 0 or height <= 0:
            raise ValueError("ابعاد اسکچ باید بزرگ‌تر از صفر باشند.")
        if plane not in ("XY", "XZ", "YZ"):
            raise ValueError("صفحه اسکچ باید XY، XZ یا YZ باشد.")
        self._checkpoint()
        number = sum(f.kind.startswith("sketch") for f in self.features) + 1
        feature = Feature(f"feature-{uuid.uuid4().hex[:12]}", "sketch_rectangle",
                          f"اسکچ مستطیل {number}",
                          {"x": float(width), "y": float(height), "z": 0.0,
                           "center_x": float(center_x), "center_y": float(center_y), "plane": plane, "elevation": float(elevation)})
        self.features.append(feature)
        return feature

    def add_sketch_polygon(self, sides: int, radius: float, center_x: float = 0.0,
                          center_y: float = 0.0, rotation_degrees: float = 0.0,
                          plane: str = "XY", elevation: float = 0.0) -> Feature:
        """Create a regular polygon sketch stored as an exact closed profile."""
        if isinstance(sides, bool) or not isinstance(sides, int) or not 3 <= sides <= 128:
            raise ValueError("تعداد ضلع چندضلعی باید عدد صحیحی بین ۳ تا ۱۲۸ باشد.")
        try:
            values = tuple(float(value) for value in
                           (radius, center_x, center_y, rotation_degrees, elevation))
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("ابعاد و موقعیت چندضلعی باید عددی معتبر باشند.") from exc
        if not all(math.isfinite(value) for value in values) or values[0] <= 0:
            raise ValueError("ابعاد و موقعیت چندضلعی باید مقادیر محدود و شعاع مثبت باشند.")
        if plane not in ("XY", "XZ", "YZ"):
            raise ValueError("صفحه اسکچ باید XY، XZ یا YZ باشد.")
        cx, cy = values[1], values[2]
        angle = math.radians(values[3])
        profile = [(cx + values[0] * math.cos(angle + 2.0 * math.pi * index / sides),
                    cy + values[0] * math.sin(angle + 2.0 * math.pi * index / sides))
                   for index in range(sides)]
        self._checkpoint()
        number = sum(f.kind.startswith("sketch") for f in self.features) + 1
        feature = Feature(f"feature-{uuid.uuid4().hex[:12]}", "sketch_polygon",
                          f"اسکچ چندضلعی {number}",
                          {"sides": sides, "radius": values[0], "center_x": cx,
                           "center_y": cy, "rotation_degrees": values[3],
                           "plane": plane, "elevation": values[4]}, True, None, profile)
        self.features.append(feature)
        return feature

    def add_sketch_arc(self, center_x: float, center_y: float, radius: float,
                       start_angle_degrees: float, end_angle_degrees: float,
                       plane: str = "XY", elevation: float = 0.0) -> Feature:
        """Create a counter-clockwise circular arc, angles measured in degrees."""
        try:
            values = tuple(float(value) for value in (center_x, center_y, radius, start_angle_degrees, end_angle_degrees, elevation))
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("پارامترهای کمان باید عددی معتبر باشند.") from exc
        if not all(math.isfinite(value) for value in values):
            raise ValueError("پارامترهای کمان باید مقادیر متناهی باشند.")
        cx, cy, r, start, end, level = values
        if r <= 0 or abs(end - start) <= 1e-9 or abs(end - start) > 360.0:
            raise ValueError("شعاع باید مثبت و اختلاف زاویه‌ها بین صفر تا ۳۶۰ درجه باشد.")
        if plane not in ("XY", "XZ", "YZ"):
            raise ValueError("صفحه کمان باید XY، XZ یا YZ باشد.")
        sweep = math.radians(end - start)
        segments = max(8, min(256, int(math.ceil(abs(sweep) / (math.pi / 36.0)))))
        profile = [(cx + r * math.cos(math.radians(start) + sweep * i / segments), cy + r * math.sin(math.radians(start) + sweep * i / segments)) for i in range(segments + 1)]
        self._checkpoint()
        number = sum(f.kind.startswith("sketch") for f in self.features) + 1
        feature = Feature(f"feature-{uuid.uuid4().hex[:12]}", "sketch_arc", f"کمان اسکچ {number}", {"center_x": cx, "center_y": cy, "radius": r, "start_angle_degrees": start, "end_angle_degrees": end, "plane": plane, "elevation": level}, True, None, profile)
        self.features.append(feature)
        return feature

    def add_sketch_polyline(self, points, plane: str = "XY", elevation: float = 0.0) -> Feature:
        """Create an open polyline sketch from two or more distinct consecutive points."""
        if plane not in ("XY", "XZ", "YZ"):
            raise ValueError("صفحه چندخطی باید XY، XZ یا YZ باشد.")
        try:
            coordinates = [(float(point[0]), float(point[1])) for point in points]
            level = float(elevation)
        except (TypeError, ValueError, IndexError, OverflowError) as exc:
            raise ValueError("نقاط چندخطی باید زوج مختصات عددی معتبر باشند.") from exc
        if len(coordinates) < 2:
            raise ValueError("چندخطی باید حداقل دو نقطه داشته باشد.")
        if not math.isfinite(level) or not all(
                math.isfinite(value) for point in coordinates for value in point):
            raise ValueError("مختصات چندخطی باید مقادیر متناهی باشند.")
        if any(math.hypot(b[0] - a[0], b[1] - a[1]) <= 1e-9
               for a, b in zip(coordinates, coordinates[1:])):
            raise ValueError("دو نقطه متوالی چندخطی نباید یکسان باشند.")
        self._checkpoint()
        number = sum(f.kind.startswith("sketch") for f in self.features) + 1
        feature = Feature(
            f"feature-{uuid.uuid4().hex[:12]}", "sketch_polyline",
            f"چندخطی اسکچ {number}",
            {"points": [[x, y] for x, y in coordinates],
             "plane": plane, "elevation": level},
            True, None, list(coordinates))
        self.features.append(feature)
        return feature

    def add_sketch_spline(self, points, plane: str = "XY", elevation: float = 0.0) -> Feature:
        """Create a smooth open Catmull-Rom spline through three or more control points."""
        if plane not in ("XY", "XZ", "YZ"):
            raise ValueError("صفحه منحنی باید XY، XZ یا YZ باشد.")
        try:
            controls = [(float(point[0]), float(point[1])) for point in points]
            level = float(elevation)
        except (TypeError, ValueError, IndexError, OverflowError) as exc:
            raise ValueError("نقاط منحنی باید زوج مختصات عددی معتبر باشند.") from exc
        if len(controls) < 3 or len(controls) > 64:
            raise ValueError("منحنی باید بین ۳ تا ۶۴ نقطه کنترل داشته باشد.")
        if not math.isfinite(level) or not all(math.isfinite(v) for p in controls for v in p):
            raise ValueError("مختصات منحنی باید متناهی باشند.")
        if any(math.hypot(b[0]-a[0], b[1]-a[1]) <= 1e-9 for a,b in zip(controls, controls[1:])):
            raise ValueError("نقاط متوالی منحنی نباید یکسان باشند.")
        padded = [controls[0], *controls, controls[-1]]
        profile = []
        for segment in range(1, len(padded)-2):
            p0,p1,p2,p3 = padded[segment-1:segment+3]
            for step in range(16):
                t=step/16.0; t2=t*t; t3=t2*t
                x=0.5*((2*p1[0])+(-p0[0]+p2[0])*t+(2*p0[0]-5*p1[0]+4*p2[0]-p3[0])*t2+(-p0[0]+3*p1[0]-3*p2[0]+p3[0])*t3)
                y=0.5*((2*p1[1])+(-p0[1]+p2[1])*t+(2*p0[1]-5*p1[1]+4*p2[1]-p3[1])*t2+(-p0[1]+3*p1[1]-3*p2[1]+p3[1])*t3)
                profile.append((x,y))
        profile.append(controls[-1])
        self._checkpoint()
        number = sum(f.kind.startswith("sketch") for f in self.features) + 1
        feature = Feature(f"feature-{uuid.uuid4().hex[:12]}", "sketch_spline",
                          f"منحنی آزاد {number}",
                          {"points": [[x,y] for x,y in controls], "plane": plane, "elevation": level},
                          True, None, profile)
        self.features.append(feature)
        return feature

    def add_sketch_line(self, start_x: float, start_y: float, end_x: float, end_y: float,
                        plane: str = "XY", elevation: float = 0.0) -> Feature:
        """Create a finite, non-zero-length line segment in a principal sketch plane."""
        try:
            values = tuple(float(value) for value in
                           (start_x, start_y, end_x, end_y, elevation))
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("مختصات خط باید عددی معتبر باشند.") from exc
        if not all(math.isfinite(value) for value in values):
            raise ValueError("مختصات خط باید مقادیر محدود و معتبر باشند.")
        sx, sy, ex, ey, level = values
        if math.hypot(ex - sx, ey - sy) <= 1e-9:
            raise ValueError("ابتدا و انتهای خط نباید یکسان باشند.")
        if plane not in ("XY", "XZ", "YZ"):
            raise ValueError("صفحه خط باید XY، XZ یا YZ باشد.")
        self._checkpoint()
        number = sum(f.kind.startswith("sketch") for f in self.features) + 1
        feature = Feature(
            f"feature-{uuid.uuid4().hex[:12]}", "sketch_line",
            f"خط اسکچ {number}",
            {"start_x": sx, "start_y": sy, "end_x": ex, "end_y": ey,
             "plane": plane, "elevation": level})
        self.features.append(feature)
        return feature

    def add_sketch_circle(self, radius: float, center_x: float = 0.0, center_y: float = 0.0, plane: str = "XY", elevation: float = 0.0) -> Feature:
        if radius <= 0:
            raise ValueError("شعاع دایره باید بزرگ‌تر از صفر باشد.")
        if plane not in ("XY", "XZ", "YZ"):
            raise ValueError("صفحه اسکچ باید XY، XZ یا YZ باشد.")
        self._checkpoint()
        number = sum(f.kind.startswith("sketch") for f in self.features) + 1
        feature = Feature(f"feature-{uuid.uuid4().hex[:12]}", "sketch_circle",
                          f"اسکچ دایره {number}",
                          {"x": float(radius), "y": 0.0, "z": 0.0, "center_x": float(center_x), "center_y": float(center_y), "plane": plane, "elevation": float(elevation)})
        self.features.append(feature)
        return feature

    def add_sketch_ellipse(self, radius_x: float, radius_y: float,
                           center_x: float = 0.0, center_y: float = 0.0,
                           rotation_degrees: float = 0.0, plane: str = "XY",
                           elevation: float = 0.0) -> Feature:
        """Create a closed, sampled ellipse profile in a principal sketch plane."""
        try:
            values = tuple(float(value) for value in
                           (radius_x, radius_y, center_x, center_y,
                            rotation_degrees, elevation))
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("ابعاد و موقعیت بیضی باید عددی معتبر باشند.") from exc
        if not all(math.isfinite(value) for value in values):
            raise ValueError("پارامترهای بیضی باید متناهی باشند.")
        rx, ry, cx, cy, rotation, level = values
        if rx <= 0 or ry <= 0:
            raise ValueError("شعاع‌های اصلی بیضی باید بزرگ‌تر از صفر باشند.")
        if plane not in ("XY", "XZ", "YZ"):
            raise ValueError("صفحه بیضی باید XY، XZ یا YZ باشد.")
        angle = math.radians(rotation)
        cosine, sine = math.cos(angle), math.sin(angle)
        profile = []
        for index in range(96):
            theta = math.tau * index / 96
            x, y = rx * math.cos(theta), ry * math.sin(theta)
            profile.append((cx + x * cosine - y * sine,
                            cy + x * sine + y * cosine))
        self._checkpoint()
        number = sum(f.kind.startswith("sketch") for f in self.features) + 1
        feature = Feature(
            f"feature-{uuid.uuid4().hex[:12]}", "sketch_ellipse",
            f"اسکچ بیضی {number}",
            {"radius_x": rx, "radius_y": ry, "center_x": cx, "center_y": cy,
             "rotation_degrees": rotation, "plane": plane, "elevation": level},
            True, None, profile)
        self.features.append(feature)
        return feature

    def add_extrude(self, sketch_id: str, depth: float, target_id=None,
                    target_body_index=0) -> Feature:
        sketch = self.get_feature(sketch_id)
        if sketch.kind not in ("sketch_rectangle", "sketch_polygon", "sketch_ellipse"):
            raise ValueError("برای Pad باید اسکچ بسته مستطیلی، چندضلعی یا بیضی انتخاب شود.")
        if not math.isfinite(float(depth)) or depth <= 0:
            raise ValueError("طول اکسترود باید عددی محدود و بزرگ‌تر از صفر باشد.")
        target = None
        body_index = self._validate_body_index(target_body_index)
        if target_id is not None:
            target = self._resolve_solid_target(target_id, include_imported=True)
        self._checkpoint()
        if sketch.kind in ("sketch_polygon", "sketch_ellipse"):
            profile = list(sketch.profile or [])
            w = h = 0.0
        else:
            w, h = sketch.parameters["x"], sketch.parameters["y"]
            cx, cy = sketch.parameters.get("center_x", 0.0), sketch.parameters.get("center_y", 0.0)
            profile = (list(sketch.profile) if sketch.profile else
                       [(cx-w/2, cy-h/2), (cx+w/2, cy-h/2),
                        (cx+w/2, cy+h/2), (cx-w/2, cy+h/2)])
        parameters = {"x": w, "y": h, "z": float(depth),
                      "plane": sketch.parameters.get("plane", "XY")}
        if target is not None:
            parameters["target_body_index"] = body_index
        feature = Feature(f"feature-{uuid.uuid4().hex[:12]}", "extrude",
                          f"Pad({sketch.name})", parameters,
                          True, sketch_id, profile,
                          target.id if target is not None else None)
        self.features.append(feature)
        return feature

    def add_loft(self, sketch_ids: list[str], target_id=None,
                 target_body_index=0) -> Feature:
        """Create a solid loft, optionally fusing it into one selected solid body."""
        if len(sketch_ids) < 2:
            raise ValueError("برای Loft حداقل دو اسکچ لازم است.")
        if len(set(sketch_ids)) != len(sketch_ids):
            raise ValueError("اسکچ‌های Loft نباید تکراری باشند.")
        sketches = [self.get_feature(sketch_id) for sketch_id in sketch_ids]
        if any(sketch.kind not in ("sketch_rectangle", "sketch_circle") for sketch in sketches):
            raise ValueError("Loft فقط بین اسکچ‌های مستطیلی و دایره‌ای پشتیبانی می‌شود.")
        if any(sketch.parameters.get("plane", "XY") != "XY" for sketch in sketches):
            raise ValueError("فعلاً تمام مقاطع Loft باید روی صفحه XY باشند.")
        heights = [float(sketch.parameters.get("elevation", 0.0)) for sketch in sketches]
        if len(set(heights)) != len(heights):
            raise ValueError("ارتفاع مقاطع Loft باید متفاوت باشد.")
        ordered = sorted(zip(heights, sketches), key=lambda item: item[0])
        heights = [height for height, _ in ordered]
        sketches = [sketch for _, sketch in ordered]
        sample_rectangle = any(sketch.kind == "sketch_circle" for sketch in sketches)
        profiles = [_loft_profile(sketch, sample_rectangle=sample_rectangle) for sketch in sketches]
        section_ids = [sketch.id for sketch in sketches]
        body_index = self._validate_body_index(target_body_index)
        target = self._resolve_solid_target(target_id, include_imported=True) if target_id is not None else None
        parameters = {"section_ids": section_ids, "sections": profiles, "heights": heights}
        if target is not None:
            parameters["target_body_index"] = body_index
        self._checkpoint()
        feature = Feature(f"feature-{uuid.uuid4().hex[:12]}", "loft", f"Loft ({len(sketches)} مقطع)",
                          parameters, True, section_ids[0], None,
                          target.id if target is not None else None)
        self.features.append(feature)
        return feature

    def add_revolve(self, sketch_id: str, target_id=None,
                    target_body_index=0) -> Feature:
        """Create a full revolve, optionally fusing it into one selected solid body."""
        sketch = self.get_feature(sketch_id)
        if sketch.kind != "sketch_rectangle":
            raise ValueError("برای Revolve باید یک اسکچ مستطیلی انتخاب شود.")
        plane = sketch.parameters.get("plane", "XY")
        if plane not in ("XY", "XZ", "YZ"):
            raise ValueError("صفحه اسکچ برای Revolve معتبر نیست.")
        target = None
        body_index = self._validate_body_index(target_body_index)
        if target_id is not None:
            target = self._resolve_solid_target(target_id, include_imported=True)
        self._checkpoint()
        w, h = float(sketch.parameters["x"]), float(sketch.parameters["y"])
        cx, cy = sketch.parameters.get("center_x", 0.0), sketch.parameters.get("center_y", 0.0)
        profile = [(cx-w/2, cy-h/2), (cx+w/2, cy-h/2),
                   (cx+w/2, cy+h/2), (cx-w/2, cy+h/2)]
        parameters = {"angle": 360.0, "axis_x": cx-w/2, "plane": plane}
        if target is not None:
            parameters["target_body_index"] = body_index
        feature = Feature(
            f"feature-{uuid.uuid4().hex[:12]}", "revolve",
            f"Revolve({sketch.name})", parameters,
            True, sketch_id, profile, target.id if target is not None else None)
        self.features.append(feature)
        return feature

    @staticmethod
    def _validate_edge_indices(edge_indices):
        if edge_indices is None:
            return None
        indices = list(edge_indices)
        if not indices or any(not isinstance(i, int) or isinstance(i, bool) for i in indices):
            raise ValueError("فهرست شماره لبه‌ها باید شامل اعداد صحیح و غیرخالی باشد.")
        if len(set(indices)) != len(indices) or any(i < 1 for i in indices):
            raise ValueError("شماره لبه‌ها باید مثبت و بدون تکرار باشند.")
        return indices

    @staticmethod
    def _validate_topology_references(references):
        if references is None:
            return None
        values = list(references)
        if not values or any(not isinstance(value, str) or not value.strip() for value in values):
            raise ValueError("فهرست شناسه‌های لبه باید شامل شناسه‌های متنی معتبر و غیرخالی باشد.")
        if len(set(values)) != len(values):
            raise ValueError("شناسه لبه تکراری است.")
        return values

    def add_fillet(self, radius: float, edge_indices=None, edge_references=None,
                   target_id=None, target_body_index=0) -> Feature:
        if radius <= 0:
            raise ValueError("شعاع فیلت باید بزرگ‌تر از صفر باشد.")
        selected = self._validate_edge_indices(edge_indices)
        references = self._validate_topology_references(edge_references)
        if selected is not None and references is not None:
            raise ValueError("انتخاب لبه باید با شماره یا شناسه انجام شود، نه هر دو.")
        target = self._resolve_solid_target(target_id, include_imported=True)
        body_index = self._validate_body_index(target_body_index)
        self._checkpoint()
        parameters = {"radius": float(radius), "target_body_index": body_index}
        if selected is not None:
            parameters["edge_indices"] = selected
        if references is not None:
            parameters["edge_references"] = references
        feature = Feature(
            f"feature-{uuid.uuid4().hex[:12]}", "fillet",
            f"Fillet R{float(radius):g}", parameters,
            True, None, None, target.id)
        self.features.append(feature)
        return feature

    def add_chamfer(self, distance: float, edge_indices=None, edge_references=None,
                    target_id=None, target_body_index=0) -> Feature:
        if distance <= 0:
            raise ValueError("فاصله پخ باید بزرگ‌تر از صفر باشد.")
        selected = self._validate_edge_indices(edge_indices)
        references = self._validate_topology_references(edge_references)
        if selected is not None and references is not None:
            raise ValueError("انتخاب لبه باید با شماره یا شناسه انجام شود، نه هر دو.")
        target = self._resolve_solid_target(target_id, include_imported=True)
        body_index = self._validate_body_index(target_body_index)
        self._checkpoint()
        parameters = {"distance": float(distance), "target_body_index": body_index}
        if selected is not None:
            parameters["edge_indices"] = selected
        if references is not None:
            parameters["edge_references"] = references
        feature = Feature(
            f"feature-{uuid.uuid4().hex[:12]}", "chamfer",
            f"Chamfer {float(distance):g}", parameters,
            True, None, None, target.id)
        self.features.append(feature)
        return feature

    def add_linear_pattern(self, count: int, spacing: float, target_id=None,
                           target_body_index=0, axis: str = "X") -> Feature:
        if isinstance(count, bool) or not isinstance(count, int) or count < 2 or count > 100:
            raise ValueError("تعداد نمونه‌ها باید بین ۲ تا ۱۰۰ باشد.")
        if not math.isfinite(float(spacing)) or spacing <= 0:
            raise ValueError("فاصله الگو باید بزرگ‌تر از صفر و معتبر باشد.")
        if axis not in ("X", "Y", "Z"):
            raise ValueError("محور الگوی خطی باید X، Y یا Z باشد.")
        target = self._resolve_solid_target(target_id, include_imported=True)
        body_index = self._validate_body_index(target_body_index)
        self._checkpoint()
        parameters = {"count": float(count), "spacing": float(spacing), "axis": axis}
        if target_id is not None or body_index != 0:
            parameters["target_body_index"] = body_index
        feature = Feature(
            f"feature-{uuid.uuid4().hex[:12]}", "linear_pattern",
            f"Linear Pattern {axis} ×{count}", parameters,
            True, None, None, target.id)
        self.features.append(feature)
        return feature

    def add_circular_pattern(self, count: int, angle_degrees: float = 360.0,
                             axis: str = "Z", target_id=None,
                             target_body_index=0) -> Feature:
        """Create a parametric circular pattern on a selected solid body."""
        if isinstance(count, bool) or not isinstance(count, int) or not 2 <= count <= 100:
            raise ValueError("تعداد نمونه‌های الگوی دورانی باید بین ۲ تا ۱۰۰ باشد.")
        if not math.isfinite(float(angle_degrees)) or not 0.0 < float(angle_degrees) <= 360.0:
            raise ValueError("زاویه الگوی دورانی باید بزرگ‌تر از صفر و حداکثر ۳۶۰ درجه باشد.")
        if axis not in ("X", "Y", "Z"):
            raise ValueError("محور الگوی دورانی باید X، Y یا Z باشد.")
        target = self._resolve_solid_target(target_id, include_imported=True)
        body_index = self._validate_body_index(target_body_index)
        self._checkpoint()
        parameters = {"count": float(count), "angle_degrees": float(angle_degrees), "axis": axis}
        if target_id is not None or body_index != 0:
            parameters["target_body_index"] = body_index
        feature = Feature(f"feature-{uuid.uuid4().hex[:12]}", "circular_pattern",
                          f"Circular Pattern ×{count}", parameters, True, None, None, target.id)
        self.features.append(feature)
        return feature

    def add_rectangular_pattern(self, count_x: int, count_y: int,
                                spacing_x: float, spacing_y: float, target_id=None,
                                target_body_index=0) -> Feature:
        """Create a parametric two-direction pattern on a selected solid body."""
        for label, count in (("X", count_x), ("Y", count_y)):
            if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 100:
                raise ValueError(f"تعداد نمونه‌های جهت {label} باید عدد صحیحی بین ۱ تا ۱۰۰ باشد.")
        if count_x * count_y < 2 or count_x * count_y > 100:
            raise ValueError("تعداد کل نمونه‌های الگوی مستطیلی باید بین ۲ تا ۱۰۰ باشد.")
        try:
            dx, dy = float(spacing_x), float(spacing_y)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("فاصله‌های الگوی مستطیلی معتبر نیستند.") from exc
        if not math.isfinite(dx) or not math.isfinite(dy):
            raise ValueError("فاصله‌های الگوی مستطیلی باید اعداد محدود باشند.")
        if (count_x > 1 and dx <= 0) or (count_y > 1 and dy <= 0):
            raise ValueError("فاصله هر جهت فعال باید بزرگ‌تر از صفر باشد.")
        target = self._resolve_solid_target(target_id, include_imported=True)
        body_index = self._validate_body_index(target_body_index)
        self._checkpoint()
        parameters = {
            "count_x": float(count_x), "count_y": float(count_y),
            "spacing_x": dx, "spacing_y": dy,
        }
        if target_id is not None or body_index != 0:
            parameters["target_body_index"] = body_index
        feature = Feature(
            f"feature-{uuid.uuid4().hex[:12]}", "rectangular_pattern",
            f"Rectangular Pattern {count_x}×{count_y}", parameters,
            True, None, None, target.id)
        self.features.append(feature)
        return feature

    def add_mirror(self, plane: str = "YZ", offset: float = 0.0, target_id=None,
                   target_body_index=0) -> Feature:
        """Mirror the selected solid or individual imported STEP body."""
        if plane not in ("XY", "XZ", "YZ"):
            raise ValueError("صفحه آینه باید XY، XZ یا YZ باشد.")
        if not math.isfinite(float(offset)):
            raise ValueError("فاصله صفحه آینه باید عددی معتبر باشد.")
        target = self._resolve_solid_target(target_id, include_imported=True)
        body_index = self._validate_body_index(target_body_index)
        self._checkpoint()
        parameters = {"plane": plane, "offset": float(offset)}
        if target_id is not None or body_index != 0:
            parameters["target_body_index"] = body_index
        feature = Feature(
            f"feature-{uuid.uuid4().hex[:12]}", "mirror",
            f"Mirror ({plane}, {float(offset):g})", parameters,
            True, None, None, target.id)
        self.features.append(feature)
        return feature

    @staticmethod
    def _validate_body_index(body_index) -> int:
        if isinstance(body_index, bool) or not isinstance(body_index, int) or body_index < 0:
            raise ValueError("شماره بدنه باید یک عدد صحیح نامنفی باشد.")
        return body_index

    def _resolve_solid_target(self, target_id=None, include_imported=False) -> Feature:
        allowed = {"box", "extrude", "revolve", "loft", "pocket", "hole",
                   "fillet", "chamfer", "linear_pattern", "circular_pattern", "rectangular_pattern", "mirror"}
        if include_imported:
            allowed.add("imported_step")
        if target_id is None:
            target = next((f for f in reversed(self.features) if f.kind in allowed), None)
        else:
            target = self.get_feature(target_id)
            if target.kind not in allowed:
                raise ValueError("ویژگی انتخاب‌شده یک بدنه قابل ویرایش نیست.")
        if target is None:
            raise ValueError("ابتدا یک حجم سه‌بعدی بسازید.")
        return target

    def _latest_solid(self) -> Feature:
        return self._resolve_solid_target()

    @staticmethod
    def _cut_reference(feature: Feature) -> tuple[str, float]:
        """Return the principal plane and distance of the solid's cutting face."""
        if feature.kind == "box":
            return "XY", float(feature.parameters["z"]) / 2.0
        if feature.kind == "extrude":
            return feature.parameters.get("plane", "XY"), float(feature.parameters["z"])
        if feature.kind in ("pocket", "hole"):
            return feature.parameters.get("plane", "XY"), float(feature.parameters.get("base_top_offset", feature.parameters.get("base_top_z", 0.0)))
        raise ValueError("برای Pocket و Hole روی این نوع حجم، مرجع سطح برش هنوز پشتیبانی نمی‌شود.")

    @staticmethod
    def _top_z(feature: Feature) -> float:
        # Backward-compatible XY top-face helper.
        return Document._cut_reference(feature)[1]

    def add_pocket(self, sketch_id: str, depth: float, target_id=None,
                   target_body_index=0) -> Feature:
        sketch = self.get_feature(sketch_id)
        if sketch.kind != "sketch_rectangle":
            raise ValueError("برای Pocket باید یک اسکچ مستطیلی انتخاب شود.")
        plane = sketch.parameters.get("plane", "XY")
        if not math.isfinite(float(depth)) or depth <= 0:
            raise ValueError("عمق Pocket باید بزرگ‌تر از صفر باشد.")
        target = self._resolve_solid_target(target_id, include_imported=True)
        body_index = self._validate_body_index(target_body_index)
        if target.kind == "imported_step":
            top_offset = float(sketch.parameters.get("elevation", 0.0))
        else:
            if body_index != 0:
                raise ValueError("شماره بدنه هدف برای این حجم نامعتبر است.")
            base_plane, top_offset = self._cut_reference(target)
            if plane != base_plane:
                raise ValueError("صفحه اسکچ Pocket باید با صفحه اصلی حجم پایه یکسان باشد.")
        self._checkpoint()
        w, h = sketch.parameters["x"], sketch.parameters["y"]
        cx, cy = sketch.parameters.get("center_x", 0.0), sketch.parameters.get("center_y", 0.0)
        profile = [(cx-w/2, cy-h/2), (cx+w/2, cy-h/2),
                   (cx+w/2, cy+h/2), (cx-w/2, cy+h/2)]
        parameters = {"x": w, "y": h, "z": float(depth), "plane": plane,
                      "base_top_offset": top_offset,
                      "base_top_z": top_offset if plane == "XY" else 0.0}
        if target.kind == "imported_step" or body_index != 0:
            parameters["target_body_index"] = body_index
        feature = Feature(f"feature-{uuid.uuid4().hex[:12]}", "pocket",
                          f"Pocket({sketch.name})", parameters,
                          True, sketch_id, profile, target.id)
        self.features.append(feature)
        return feature

    def add_hole(self, sketch_id: str, depth: float, target_id=None,
                 target_body_index=0) -> Feature:
        sketch = self.get_feature(sketch_id)
        if sketch.kind != "sketch_circle":
            raise ValueError("برای Hole باید یک اسکچ دایره‌ای انتخاب شود.")
        plane = sketch.parameters.get("plane", "XY")
        if not math.isfinite(float(depth)) or depth <= 0:
            raise ValueError("عمق سوراخ باید بزرگ‌تر از صفر باشد.")
        target = self._resolve_solid_target(target_id, include_imported=True)
        body_index = self._validate_body_index(target_body_index)
        if target.kind == "imported_step":
            top_offset = float(sketch.parameters.get("elevation", 0.0))
        else:
            if body_index != 0:
                raise ValueError("شماره بدنه هدف برای این حجم نامعتبر است.")
            base_plane, top_offset = self._cut_reference(target)
            if plane != base_plane:
                raise ValueError("صفحه اسکچ Hole باید با صفحه اصلی حجم پایه یکسان باشد.")
        self._checkpoint()
        radius = float(sketch.parameters["x"])
        parameters = {"x": radius, "z": float(depth), "plane": plane,
                      "center_x": sketch.parameters.get("center_x", 0.0),
                      "center_y": sketch.parameters.get("center_y", 0.0),
                      "base_top_offset": top_offset,
                      "base_top_z": top_offset if plane == "XY" else 0.0}
        if target.kind == "imported_step" or body_index != 0:
            parameters["target_body_index"] = body_index
        feature = Feature(f"feature-{uuid.uuid4().hex[:12]}", "hole",
                          f"Hole({sketch.name})", parameters,
                          True, sketch_id, None, target.id)
        self.features.append(feature)
        return feature

    _SKETCH_DIMENSIONS = {
        "sketch_rectangle": {"width": "x", "height": "y", "center_x": "center_x", "center_y": "center_y", "elevation": "elevation"},
        "sketch_circle": {"radius": "x", "diameter": "x", "center_x": "center_x", "center_y": "center_y", "elevation": "elevation"},
    }

    def add_dimension_constraint(self, sketch_id: str, dimension: str, value: float) -> dict[str, Any]:
        """Add a persistent driving dimension to a sketch."""
        sketch = self.get_feature(sketch_id)
        mapping = self._SKETCH_DIMENSIONS.get(sketch.kind)
        if mapping is None or dimension not in mapping:
            raise ValueError("نوع یا بُعد قید برای این اسکچ پشتیبانی نمی‌شود.")
        numeric = float(value)
        if not math.isfinite(numeric):
            raise ValueError("مقدار قید باید عددی معتبر باشد.")
        if dimension in ("width", "height", "radius", "diameter") and numeric <= 0:
            raise ValueError("طول، عرض، شعاع و قطر باید بزرگ‌تر از صفر باشند.")
        canonical_dimension = "radius" if dimension == "diameter" else dimension
        if any(("radius" if item.get("dimension") == "diameter" else item.get("dimension")) == canonical_dimension
               for item in sketch.constraints):
            raise ValueError("برای این بُعد از قبل قید اندازه‌گذاری وجود دارد.")
        self._checkpoint()
        constraint = {"id": f"constraint-{uuid.uuid4().hex[:12]}",
                      "kind": "dimension", "dimension": dimension, "value": numeric}
        sketch.constraints.append(constraint)
        sketch.parameters[mapping[dimension]] = numeric / 2.0 if dimension == "diameter" else numeric
        self._refresh_sketch_dependents(sketch)
        return constraint

    def add_origin_constraint(self, sketch_id: str) -> dict[str, Any]:
        """Constrain a sketch origin to the global sketch origin."""
        sketch = self.get_feature(sketch_id)
        if sketch.kind not in ("sketch_rectangle", "sketch_circle"):
            raise ValueError("قید مبدأ فقط برای اسکچ مستطیلی یا دایره‌ای پشتیبانی می‌شود.")
        if any(item.get("kind") == "coincident_origin" for item in sketch.constraints):
            raise ValueError("قید مبدأ برای این اسکچ از قبل ثبت شده است.")
        self._checkpoint()
        constraint = {"id": f"constraint-{uuid.uuid4().hex[:12]}",
                      "kind": "coincident_origin", "value": [0.0, 0.0]}
        sketch.constraints.append(constraint)
        sketch.parameters["center_x"] = 0.0
        sketch.parameters["center_y"] = 0.0
        self._refresh_sketch_dependents(sketch)
        return constraint

    def add_line_orientation_constraint(self, sketch_id: str, orientation: str) -> dict[str, Any]:
        """Apply a persistent horizontal or vertical constraint to a sketch line."""
        sketch = self.get_feature(sketch_id)
        if sketch.kind != "sketch_line":
            raise ValueError("قید افقی و عمودی فقط برای جزء خط مستقیم پشتیبانی می‌شود.")
        if orientation not in ("horizontal", "vertical"):
            raise ValueError("نوع قید باید horizontal یا vertical باشد.")
        if any(item.get("kind") == orientation for item in sketch.constraints):
            raise ValueError("این قید از قبل برای خط ثبت شده است.")
        p = sketch.parameters
        self._checkpoint()
        if orientation == "horizontal":
            p["end_y"] = float(p["start_y"])
        else:
            p["end_x"] = float(p["start_x"])
        constraint = {"id": f"constraint-{uuid.uuid4().hex[:12]}",
                      "kind": orientation}
        sketch.constraints.append(constraint)
        return constraint

    def add_line_relation_constraint(self, first_id: str, second_id: str, relation: str) -> dict[str, Any]:
        """Constrain the first sketch line parallel or perpendicular to the second."""
        first, second = self.get_feature(first_id), self.get_feature(second_id)
        if first_id == second_id:
            raise ValueError("برای قید رابطه‌ای باید دو خط متفاوت انتخاب شوند.")
        if first.kind != "sketch_line" or second.kind != "sketch_line":
            raise ValueError("قید موازی و عمود فقط بین دو خط مستقیم اسکچ قابل اعمال است.")
        if relation not in ("parallel", "perpendicular"):
            raise ValueError("نوع رابطه باید parallel یا perpendicular باشد.")
        p, q = first.parameters, second.parameters
        if p.get("plane", "XY") != q.get("plane", "XY") or not math.isclose(
                float(p.get("elevation", 0.0)), float(q.get("elevation", 0.0)),
                rel_tol=0.0, abs_tol=1e-9):
            raise ValueError("دو خط باید روی یک صفحه و در یک ارتفاع باشند.")
        if any(item.get("kind") == relation and item.get("target_id") == second_id
               for item in first.constraints):
            raise ValueError("این رابطه بین دو خط از قبل ثبت شده است.")
        ax, ay = float(p["end_x"])-float(p["start_x"]), float(p["end_y"])-float(p["start_y"])
        bx, by = float(q["end_x"])-float(q["start_x"]), float(q["end_y"])-float(q["start_y"])
        length_a, length_b = math.hypot(ax, ay), math.hypot(bx, by)
        if min(length_a, length_b) <= 1e-9:
            raise ValueError("طول هر دو خط باید مثبت باشد.")
        ux, uy = bx/length_b, by/length_b
        if relation == "perpendicular":
            ux, uy = -uy, ux
        if ax*ux + ay*uy < 0:
            ux, uy = -ux, -uy
        self._checkpoint()
        p["end_x"] = float(p["start_x"]) + ux*length_a
        p["end_y"] = float(p["start_y"]) + uy*length_a
        constraint = {"id": f"constraint-{uuid.uuid4().hex[:12]}",
                      "kind": relation, "target_id": second_id}
        first.constraints.append(constraint)
        return constraint

    def add_sketch_relation_constraint(self, first_id: str, second_id: str, relation: str) -> dict[str, Any]:
        """Apply tangent, concentric or equal relations to compatible sketch entities."""
        first, second = self.get_feature(first_id), self.get_feature(second_id)
        if first_id == second_id:
            raise ValueError("برای قید رابطه‌ای باید دو جزء متفاوت انتخاب شوند.")
        if relation not in ("tangent", "internal_tangent", "concentric", "equal"):
            raise ValueError("نوع قید رابطه‌ای پشتیبانی نمی‌شود.")
        if first.kind != second.kind or first.kind not in ("sketch_circle", "sketch_line"):
            raise ValueError("این قید فقط بین دو دایره یا دو خط هم‌نوع پشتیبانی می‌شود.")
        p, q = first.parameters, second.parameters
        if p.get("plane", "XY") != q.get("plane", "XY") or not math.isclose(
                float(p.get("elevation", 0.0)), float(q.get("elevation", 0.0)),
                rel_tol=0.0, abs_tol=1e-9):
            raise ValueError("دو جزء باید روی یک صفحه و در یک ارتفاع باشند.")
        if relation in ("tangent", "internal_tangent") and first.kind != "sketch_circle":
            raise ValueError("قید مماس فعلاً فقط بین دو دایره پشتیبانی می‌شود.")
        if relation == "concentric" and first.kind != "sketch_circle":
            raise ValueError("قید هم‌مرکز فقط بین دو دایره پشتیبانی می‌شود.")
        if any(item.get("kind") == relation and item.get("target_id") == second_id
               for item in first.constraints):
            raise ValueError("این قید بین دو جزء از قبل ثبت شده است.")
        if first.kind == "sketch_circle":
            ax, ay = float(p.get("center_x", 0.0)), float(p.get("center_y", 0.0))
            bx, by = float(q.get("center_x", 0.0)), float(q.get("center_y", 0.0))
            ra, rb = float(p["x"]), float(q["x"])
            if min(ra, rb) <= 0:
                raise ValueError("شعاع هر دو دایره باید مثبت باشد.")
            if relation == "concentric":
                new_x, new_y = bx, by
            elif relation == "equal":
                new_x, new_y = ax, ay
            else:
                dx, dy = ax-bx, ay-by
                distance = math.hypot(dx, dy)
                if distance <= 1e-9:
                    dx, dy, distance = 1.0, 0.0, 1.0
                if relation == "internal_tangent":
                    offset = abs(ra-rb)
                    if offset <= 1e-9:
                        raise ValueError("مماس داخلی برای دو دایره هم‌شعاع تعریف نمی‌شود.")
                else:
                    offset = ra+rb
                new_x, new_y = bx + dx/distance*offset, by + dy/distance*offset
        else:
            ax, ay = float(p["end_x"])-float(p["start_x"]), float(p["end_y"])-float(p["start_y"])
            bx, by = float(q["end_x"])-float(q["start_x"]), float(q["end_y"])-float(q["start_y"])
            la, lb = math.hypot(ax, ay), math.hypot(bx, by)
            if min(la, lb) <= 1e-9:
                raise ValueError("طول هر دو خط باید مثبت باشد.")
            if relation == "equal":
                new_x = float(p["start_x"]) + ax/la*lb
                new_y = float(p["start_y"]) + ay/la*lb
            else:
                raise ValueError("قید مماس و هم‌مرکز برای خطوط مستقیم تعریف نشده است.")
        self._checkpoint()
        if first.kind == "sketch_circle":
            if relation != "equal":
                p["center_x"], p["center_y"] = new_x, new_y
            if relation == "equal":
                p["x"] = rb
        else:
            p["end_x"], p["end_y"] = new_x, new_y
        constraint = {"id": f"constraint-{uuid.uuid4().hex[:12]}",
                      "kind": relation, "target_id": second_id}
        first.constraints.append(constraint)
        return constraint

    def add_coincident_constraint(self, first_id: str, first_point: str,
                                  second_id: str, second_point: str) -> dict[str, Any]:
        """Coincide selected endpoints of two sketch lines by moving the first endpoint."""
        first, second = self.get_feature(first_id), self.get_feature(second_id)
        if first_id == second_id:
            raise ValueError("برای قید اتصال باید دو خط متفاوت انتخاب شوند.")
        if first.kind != "sketch_line" or second.kind != "sketch_line":
            raise ValueError("قید اتصال نقاط فعلاً فقط برای دو خط اسکچ پشتیبانی می‌شود.")
        if first_point not in ("start", "end") or second_point not in ("start", "end"):
            raise ValueError("نقطه باید start یا end باشد.")
        p, q = first.parameters, second.parameters
        if p.get("plane", "XY") != q.get("plane", "XY") or not math.isclose(
                float(p.get("elevation", 0.0)), float(q.get("elevation", 0.0)),
                rel_tol=0.0, abs_tol=1e-9):
            raise ValueError("دو خط باید روی یک صفحه و در یک ارتفاع باشند.")
        target_x, target_y = float(q[f"{second_point}_x"]), float(q[f"{second_point}_y"])
        other = "end" if first_point == "start" else "start"
        if math.hypot(target_x-float(p[f"{other}_x"]), target_y-float(p[f"{other}_y"])) <= 1e-9:
            raise ValueError("قید اتصال باعث ایجاد خط با طول صفر می‌شود.")
        if any(item.get("kind") == "coincident" and item.get("target_id") == second_id
               and item.get("first_point") == first_point
               and item.get("second_point") == second_point for item in first.constraints):
            raise ValueError("این قید اتصال از قبل ثبت شده است.")
        self._checkpoint()
        p[f"{first_point}_x"], p[f"{first_point}_y"] = target_x, target_y
        constraint = {"id": f"constraint-{uuid.uuid4().hex[:12]}",
                      "kind": "coincident", "target_id": second_id,
                      "first_point": first_point, "second_point": second_point}
        first.constraints.append(constraint)
        return constraint

    def add_line_angle_constraint(self, sketch_id: str, angle_degrees: float) -> dict[str, Any]:
        """Set a sketch line's directed angle while preserving its length."""
        sketch = self.get_feature(sketch_id)
        if sketch.kind != "sketch_line":
            raise ValueError("قید زاویه فقط برای خط مستقیم اسکچ پشتیبانی می‌شود.")
        try:
            angle = float(angle_degrees)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("زاویه باید عددی معتبر باشد.") from exc
        if not math.isfinite(angle) or not -360.0 <= angle <= 360.0:
            raise ValueError("زاویه باید عددی متناهی بین ۳۶۰- تا ۳۶۰ درجه باشد.")
        if any(item.get("kind") == "angle" for item in sketch.constraints):
            raise ValueError("قید زاویه از قبل برای این خط ثبت شده است.")
        p = sketch.parameters
        dx, dy = float(p["end_x"])-float(p["start_x"]), float(p["end_y"])-float(p["start_y"])
        length = math.hypot(dx, dy)
        if length <= 1e-9:
            raise ValueError("طول خط باید مثبت باشد.")
        radians = math.radians(angle)
        self._checkpoint()
        p["end_x"] = float(p["start_x"]) + length*math.cos(radians)
        p["end_y"] = float(p["start_y"]) + length*math.sin(radians)
        constraint = {"id": f"constraint-{uuid.uuid4().hex[:12]}",
                      "kind": "angle", "value_degrees": angle}
        sketch.constraints.append(constraint)
        return constraint

    def add_line_length_constraint(self, sketch_id: str, length: float) -> dict[str, Any]:
        """Set a sketch line length while preserving its current direction."""
        sketch = self.get_feature(sketch_id)
        if sketch.kind != "sketch_line":
            raise ValueError("قید طول فقط برای خط مستقیم اسکچ پشتیبانی می‌شود.")
        try:
            target = float(length)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("طول باید عددی معتبر باشد.") from exc
        if not math.isfinite(target) or target <= 1e-9:
            raise ValueError("طول خط باید عددی متناهی و بزرگ‌تر از صفر باشد.")
        if any(item.get("kind") == "length" for item in sketch.constraints):
            raise ValueError("قید طول از قبل برای این خط ثبت شده است.")
        p = sketch.parameters
        dx, dy = float(p["end_x"])-float(p["start_x"]), float(p["end_y"])-float(p["start_y"])
        current = math.hypot(dx, dy)
        if current <= 1e-9:
            raise ValueError("طول فعلی خط باید مثبت باشد.")
        self._checkpoint()
        scale = target/current
        p["end_x"] = float(p["start_x"]) + dx*scale
        p["end_y"] = float(p["start_y"]) + dy*scale
        constraint = {"id": f"constraint-{uuid.uuid4().hex[:12]}",
                      "kind": "length", "value": target}
        sketch.constraints.append(constraint)
        return constraint

    def add_symmetric_constraint(self, first_id: str, second_id: str,
                                 axis: str = "vertical") -> dict[str, Any]:
        """Mirror the first circle's center across a principal axis through the origin."""
        first, second = self.get_feature(first_id), self.get_feature(second_id)
        if first_id == second_id:
            raise ValueError("برای تقارن باید دو جزء متفاوت انتخاب شوند.")
        if first.kind != second.kind or first.kind not in ("sketch_circle", "sketch_rectangle", "sketch_line"):
            raise ValueError("قید تقارن فقط بین دو دایره یا دو مستطیل هم‌نوع پشتیبانی می‌شود.")
        if axis not in ("vertical", "horizontal"):
            raise ValueError("محور تقارن باید vertical یا horizontal باشد.")
        p, q = first.parameters, second.parameters
        if p.get("plane", "XY") != q.get("plane", "XY") or not math.isclose(
                float(p.get("elevation", 0.0)), float(q.get("elevation", 0.0)),
                rel_tol=0.0, abs_tol=1e-9):
            raise ValueError("دو دایره باید روی یک صفحه و در یک ارتفاع باشند.")
        if any(item.get("kind") == "symmetric" and item.get("target_id") == second_id
               for item in first.constraints):
            raise ValueError("قید تقارن بین این دو دایره از قبل ثبت شده است.")
        if first.kind == "sketch_line":
            if any(item.get("kind") == "symmetric" for item in first.constraints):
                raise ValueError("قید تقارن برای این خط از قبل ثبت شده است.")
            mirrored = {"start_x": -float(q["start_x"]) if axis == "vertical" else float(q["start_x"]), "start_y": float(q["start_y"]) if axis == "vertical" else -float(q["start_y"]), "end_x": -float(q["end_x"]) if axis == "vertical" else float(q["end_x"]), "end_y": float(q["end_y"]) if axis == "vertical" else -float(q["end_y"])}
            dx, dy = mirrored["end_x"]-mirrored["start_x"], mirrored["end_y"]-mirrored["start_y"]
            length, angle = math.hypot(dx, dy), math.degrees(math.atan2(dy, dx))
            if length <= 1e-9: raise ValueError("طول خط مرجع تقارن باید مثبت باشد.")
            for item in first.constraints:
                kind = item.get("kind")
                if kind == "length" and not math.isclose(float(item["value"]), length, rel_tol=0.0, abs_tol=1e-9): raise ValueError("قید طول با تقارن خط تعارض دارد.")
                if kind == "angle":
                    delta = math.radians(angle-float(item["value_degrees"]))
                    if not math.isclose(math.sin(delta), 0.0, abs_tol=1e-9) or not math.isclose(math.cos(delta), 1.0, abs_tol=1e-9): raise ValueError("قید زاویه با تقارن خط تعارض دارد.")
                if kind == "horizontal" and not math.isclose(dy, 0.0, abs_tol=1e-9): raise ValueError("قید افقی با تقارن خط تعارض دارد.")
                if kind == "vertical" and not math.isclose(dx, 0.0, abs_tol=1e-9): raise ValueError("قید عمودی با تقارن خط تعارض دارد.")
                if kind not in ("length", "angle", "horizontal", "vertical"): raise ValueError("ترکیب تقارن خط با این قید رابطه‌ای پشتیبانی نمی‌شود.")
            self._checkpoint()
            p.update(mirrored)
            constraint = {"id": f"constraint-{uuid.uuid4().hex[:12]}", "kind": "symmetric", "target_id": second_id, "axis": axis}
            first.constraints.append(constraint)
            return constraint
        cx, cy = float(q.get("center_x", 0.0)), float(q.get("center_y", 0.0))
        target_x, target_y = (-cx, cy) if axis == "vertical" else (cx, -cy)
        expected_dimensions = ({"width": float(q["x"]), "height": float(q["y"])}
                               if first.kind == "sketch_rectangle"
                               else {"radius": float(q["x"])})
        for item in first.constraints:
            if item.get("kind") == "coincident_origin":
                if abs(target_x) > 1e-9 or abs(target_y) > 1e-9:
                    raise ValueError("قید تقارن با قید مبدأ جزء اول تعارض دارد.")
            dimension = item.get("dimension")
            if dimension in ("center_x", "center_y"):
                expected = target_x if dimension == "center_x" else target_y
                if not math.isclose(float(item.get("value")), expected,
                                    rel_tol=0.0, abs_tol=1e-9):
                    raise ValueError("قید مختصات مرکز با تقارن تعارض دارد.")
            if dimension in ("radius", "diameter", "width", "height"):
                canonical = "radius" if dimension in ("radius", "diameter") else dimension
                expected = expected_dimensions.get(canonical)
                if expected is not None:
                    if dimension == "diameter":
                        expected *= 2.0
                    if not math.isclose(float(item.get("value")), expected,
                                        rel_tol=0.0, abs_tol=1e-9):
                        raise ValueError("قید اندازه با تقارن تعارض دارد.")
        self._checkpoint()
        p["center_x"], p["center_y"] = target_x, target_y
        if first.kind == "sketch_rectangle":
            p["x"], p["y"] = float(q["x"]), float(q["y"])
        else:
            p["x"] = float(q["x"])
        constraint = {"id": f"constraint-{uuid.uuid4().hex[:12]}",
                      "kind": "symmetric", "target_id": second_id, "axis": axis}
        first.constraints.append(constraint)
        self._refresh_sketch_dependents(first)
        return constraint

    def move_sketch_entity(self, sketch_id: str, dx: float, dy: float) -> None:
        """Translate an under-constrained sketch entity without changing its shape."""
        sketch = self.get_feature(sketch_id)
        if sketch.kind not in ("sketch_line", "sketch_rectangle", "sketch_circle"):
            raise ValueError("حرکت آزاد فعلاً برای خط، مستطیل و دایره اسکچ پشتیبانی می‌شود.")
        try:
            tx, ty = float(dx), float(dy)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("جابجایی باید عددی معتبر باشد.") from exc
        if not math.isfinite(tx) or not math.isfinite(ty):
            raise ValueError("جابجایی باید متناهی باشد.")
        if abs(tx) <= 1e-12 and abs(ty) <= 1e-12:
            raise ValueError("مقدار جابجایی نباید صفر باشد.")
        if any(item.get("kind") in ("coincident", "parallel", "perpendicular",
                                    "tangent", "concentric", "equal", "symmetric")
               for item in sketch.constraints):
            raise ValueError("حرکت آزاد این جزء به‌دلیل قید رابطه‌ای نیازمند حل‌گر قیود است.")
        if any(item.get("kind") == "coincident_origin" for item in sketch.constraints):
            raise ValueError("جزء دارای قید مبدأ قابل جابجایی آزاد نیست.")
        locked = {item.get("dimension") for item in sketch.constraints}
        if ("center_x" in locked and abs(tx) > 1e-9) or (
                "center_y" in locked and abs(ty) > 1e-9):
            raise ValueError("جابجایی با قید مختصات مرکز تعارض دارد.")
        self._checkpoint()
        p = sketch.parameters
        if sketch.kind == "sketch_line":
            for endpoint in ("start", "end"):
                p[f"{endpoint}_x"] = float(p[f"{endpoint}_x"]) + tx
                p[f"{endpoint}_y"] = float(p[f"{endpoint}_y"]) + ty
        else:
            p["center_x"] = float(p.get("center_x", 0.0)) + tx
            p["center_y"] = float(p.get("center_y", 0.0)) + ty
            if sketch.kind == "sketch_rectangle" and sketch.profile:
                sketch.profile = [(x + tx, y + ty) for x, y in sketch.profile]
            self._refresh_sketch_dependents(sketch)

    def remove_sketch_constraint(self, sketch_id: str, constraint_id: str) -> bool:
        sketch = self.get_feature(sketch_id)
        index = next((i for i, item in enumerate(sketch.constraints)
                      if item.get("id") == constraint_id), None)
        if index is None:
            return False
        self._checkpoint()
        sketch.constraints.pop(index)
        return True

    def solve_sketch_constraints(self, sketch_id: str) -> dict[str, Any]:
        """Reapply supported scalar and relationship constraints deterministically."""
        sketch = self.get_feature(sketch_id)
        if sketch.kind == "sketch_line":
            constraints = sketch.constraints
            supported_kinds = {"symmetric", "length", "angle", "horizontal",
                               "vertical", "equal", "parallel", "perpendicular",
                               "coincident"}
            for item in constraints:
                kind = item.get("kind")
                if kind not in supported_kinds:
                    raise ValueError("نوع قید خط پشتیبانی نمی‌شود.")
                if kind == "length":
                    try:
                        value = float(item.get("value"))
                    except (TypeError, ValueError, OverflowError) as exc:
                        raise ValueError("قید طول خط باید عددی معتبر باشد.") from exc
                    if not math.isfinite(value) or value <= 1e-9:
                        raise ValueError("قید طول خط باید متناهی و بزرگ‌تر از صفر باشد.")
                if kind == "angle":
                    try:
                        value = float(item.get("value_degrees"))
                    except (TypeError, ValueError, OverflowError) as exc:
                        raise ValueError("قید زاویه خط باید عددی معتبر باشد.") from exc
                    if not math.isfinite(value) or not -360.0 <= value <= 360.0:
                        raise ValueError("قید زاویه خط باید متناهی و بین ۳۶۰- تا ۳۶۰ درجه باشد.")
            symmetric = [item for item in constraints if item.get("kind") == "symmetric"]
            if symmetric:
                if len(symmetric) != 1: raise ValueError("برای هر خط فقط یک قید تقارن پشتیبانی می‌شود.")
                relation = symmetric[0]
                target = self.get_feature(relation.get("target_id"))
                if target.kind != "sketch_line": raise ValueError("هدف قید تقارن خط باید خط اسکچ باشد.")
                p, q = sketch.parameters, target.parameters
                if p.get("plane", "XY") != q.get("plane", "XY") or not math.isclose(float(p.get("elevation", 0.0)), float(q.get("elevation", 0.0)), rel_tol=0.0, abs_tol=1e-9): raise ValueError("دو خط تقارن باید روی یک صفحه و در یک ارتفاع باشند.")
                axis = relation.get("axis", "vertical")
                if axis not in ("vertical", "horizontal"): raise ValueError("محور قید تقارن نامعتبر است.")
                mirrored = {"start_x": -float(q["start_x"]) if axis == "vertical" else float(q["start_x"]), "start_y": float(q["start_y"]) if axis == "vertical" else -float(q["start_y"]), "end_x": -float(q["end_x"]) if axis == "vertical" else float(q["end_x"]), "end_y": float(q["end_y"]) if axis == "vertical" else -float(q["end_y"])}
                dx, dy = mirrored["end_x"]-mirrored["start_x"], mirrored["end_y"]-mirrored["start_y"]
                length, angle = math.hypot(dx, dy), math.atan2(dy, dx)
                for item in constraints:
                    kind = item.get("kind")
                    if kind == "length" and not math.isclose(float(item["value"]), length, rel_tol=0.0, abs_tol=1e-9): raise ValueError("قید طول با تقارن خط تعارض دارد.")
                    if kind == "angle":
                        delta = angle-math.radians(float(item["value_degrees"]))
                        if not math.isclose(math.sin(delta), 0.0, abs_tol=1e-9) or not math.isclose(math.cos(delta), 1.0, abs_tol=1e-9): raise ValueError("قید زاویه با تقارن خط تعارض دارد.")
                    if kind == "horizontal" and not math.isclose(dy, 0.0, abs_tol=1e-9): raise ValueError("قید افقی با تقارن خط تعارض دارد.")
                    if kind == "vertical" and not math.isclose(dx, 0.0, abs_tol=1e-9): raise ValueError("قید عمودی با تقارن خط تعارض دارد.")
                    if kind not in ("symmetric", "length", "angle", "horizontal", "vertical"): raise ValueError("ترکیب تقارن خط با این قید رابطه‌ای پشتیبانی نمی‌شود.")
                changed = any(not math.isclose(float(p[key]), value, rel_tol=0.0, abs_tol=1e-9) for key, value in mirrored.items())
                if changed:
                    self._checkpoint()
                    p.update(mirrored)
                applied = ["symmetric"] + [name for name in ("length", "angle", "horizontal", "vertical") if any(item.get("kind") == name for item in constraints)]
                return {"solved": True, "applied_dimensions": applied, "origin_locked": False, "status": None}
            lengths = [float(item["value"]) for item in constraints if item.get("kind") == "length"]
            equal_lengths = []
            for item in constraints:
                if item.get("kind") != "equal":
                    continue
                target = self.get_feature(item.get("target_id"))
                if target.kind != "sketch_line":
                    raise ValueError("هدف قید طول مساوی باید خط اسکچ باشد.")
                q = target.parameters
                target_length = math.hypot(
                    float(q["end_x"])-float(q["start_x"]),
                    float(q["end_y"])-float(q["start_y"]))
                if target_length <= 1e-9:
                    raise ValueError("طول خط مرجع قید مساوی باید مثبت باشد.")
                equal_lengths.append(target_length)
            if equal_lengths and any(not math.isclose(
                    equal_lengths[0], value, rel_tol=0.0, abs_tol=1e-9)
                    for value in equal_lengths[1:]):
                raise ValueError("قیود طول مساوی خط با یکدیگر تعارض دارند.")
            if lengths and equal_lengths and not math.isclose(
                    lengths[0], equal_lengths[0], rel_tol=0.0, abs_tol=1e-9):
                raise ValueError("قید طول با قید طول مساوی تعارض دارد.")
            angles = [float(item["value_degrees"]) for item in constraints if item.get("kind") == "angle"]
            horizontal = any(item.get("kind") == "horizontal" for item in constraints)
            vertical = any(item.get("kind") == "vertical" for item in constraints)
            if horizontal and vertical:
                raise ValueError("قیود افقی و عمودی با یکدیگر تعارض دارند.")
            if len(lengths) > 1 and any(not math.isclose(lengths[0], value, rel_tol=0.0, abs_tol=1e-9) for value in lengths[1:]):
                raise ValueError("قیود طول خط با یکدیگر تعارض دارند.")
            if len(angles) > 1 and any(not math.isclose(angles[0], value, rel_tol=0.0, abs_tol=1e-9) for value in angles[1:]):
                raise ValueError("قیود زاویه خط با یکدیگر تعارض دارند.")
            p = sketch.parameters
            original_sx, original_sy = float(p["start_x"]), float(p["start_y"])
            original_dx = float(p["end_x"])-original_sx
            original_dy = float(p["end_y"])-original_sy
            sx, sy = original_sx, original_sy
            fixed_end = None
            start_is_coincident = False
            for item in constraints:
                if item.get("kind") != "coincident":
                    continue
                target = self.get_feature(item.get("target_id"))
                if target.kind != "sketch_line":
                    raise ValueError("هدف قید اتصال باید خط اسکچ باشد.")
                q = target.parameters
                if p.get("plane", "XY") != q.get("plane", "XY") or not math.isclose(
                        float(p.get("elevation", 0.0)), float(q.get("elevation", 0.0)),
                        rel_tol=0.0, abs_tol=1e-9):
                    raise ValueError("دو خط قید اتصال باید روی یک صفحه و در یک ارتفاع باشند.")
                first_point, second_point = item.get("first_point"), item.get("second_point")
                if first_point not in ("start", "end") or second_point not in ("start", "end"):
                    raise ValueError("نقطه قید اتصال نامعتبر است.")
                target_point = (float(q[f"{second_point}_x"]), float(q[f"{second_point}_y"]))
                if first_point == "start":
                    if (not math.isclose(sx, original_sx, abs_tol=1e-9) or
                            not math.isclose(sy, original_sy, abs_tol=1e-9)) and (
                            not math.isclose(sx, target_point[0], abs_tol=1e-9) or
                            not math.isclose(sy, target_point[1], abs_tol=1e-9)):
                        raise ValueError("قیود اتصال مبدأ خط با یکدیگر تعارض دارند.")
                    sx, sy = target_point
                    start_is_coincident = True
                else:
                    if fixed_end is not None and (
                            not math.isclose(fixed_end[0], target_point[0], abs_tol=1e-9) or
                            not math.isclose(fixed_end[1], target_point[1], abs_tol=1e-9)):
                        raise ValueError("قیود اتصال انتهای خط با یکدیگر تعارض دارند.")
                    fixed_end = target_point
            if start_is_coincident and fixed_end is None:
                fixed_end = (float(p["end_x"]), float(p["end_y"]))
            if fixed_end is not None:
                dx, dy = fixed_end[0]-sx, fixed_end[1]-sy
            else:
                dx, dy = original_dx, original_dy
            current_length = math.hypot(dx, dy)
            if current_length <= 1e-9:
                raise ValueError("طول فعلی خط باید مثبت باشد.")
            relation_angles = []
            for item in constraints:
                if item.get("kind") not in ("parallel", "perpendicular"):
                    continue
                target = self.get_feature(item.get("target_id"))
                if target.kind != "sketch_line":
                    raise ValueError("هدف قید رابطه‌ای باید خط اسکچ باشد.")
                q = target.parameters
                tx = float(q["end_x"])-float(q["start_x"])
                ty = float(q["end_y"])-float(q["start_y"])
                target_length = math.hypot(tx, ty)
                if target_length <= 1e-9:
                    raise ValueError("طول خط مرجع قید رابطه‌ای باید مثبت باشد.")
                target_angle = math.atan2(ty, tx)
                if item["kind"] == "perpendicular":
                    target_angle += math.pi / 2.0
                if math.cos(target_angle)*dx + math.sin(target_angle)*dy < 0:
                    target_angle += math.pi
                relation_angles.append(target_angle)
            if relation_angles and any(
                    abs(math.atan2(math.sin(value-relation_angles[0]),
                                   math.cos(value-relation_angles[0]))) > 1e-9
                    for value in relation_angles[1:]):
                raise ValueError("قیود موازی/عمود خط با یکدیگر تعارض دارند.")
            angle = angles[0] if angles else (relation_angles[0] if relation_angles else
                    0.0 if horizontal else math.pi/2.0 if vertical else None)
            if angles and relation_angles and abs(math.atan2(
                    math.sin(math.radians(angles[0])-relation_angles[0]),
                    math.cos(math.radians(angles[0])-relation_angles[0]))) > 1e-9:
                raise ValueError("قید زاویه با قید موازی/عمود تعارض دارد.")
            if angle is not None and horizontal and not math.isclose(math.sin(angle if not angles else math.radians(angle)), 0.0, abs_tol=1e-9):
                raise ValueError("قید جهت با قید افقی تعارض دارد.")
            if angle is not None and vertical and not math.isclose(abs(math.cos(angle if not angles else math.radians(angle))), 0.0, abs_tol=1e-9):
                raise ValueError("قید جهت با قید عمودی تعارض دارد.")
            radians = math.radians(angle) if angles else angle
            if radians is None:
                radians = math.atan2(dy, dx)
            target_length = lengths[0] if lengths else (
                equal_lengths[0] if equal_lengths else current_length)
            new_end = (sx + target_length*math.cos(radians), sy + target_length*math.sin(radians))
            if not all(math.isfinite(value) for value in new_end):
                raise ValueError("حل قیود به مختصات نامعتبر منجر شد.")
            if fixed_end is not None and (
                    not math.isclose(new_end[0], fixed_end[0], abs_tol=1e-9) or
                    not math.isclose(new_end[1], fixed_end[1], abs_tol=1e-9)):
                raise ValueError("قید اتصال با طول یا جهت خط تعارض دارد.")
            changed = not (
                math.isclose(float(p["start_x"]), sx, abs_tol=1e-9) and
                math.isclose(float(p["start_y"]), sy, abs_tol=1e-9) and
                math.isclose(float(p["end_x"]), new_end[0], abs_tol=1e-9) and
                math.isclose(float(p["end_y"]), new_end[1], abs_tol=1e-9))
            if changed:
                self._checkpoint()
                p["start_x"], p["start_y"] = sx, sy
                p["end_x"], p["end_y"] = new_end
            return {"solved": True, "applied_dimensions": sorted(
                        (["length"] if lengths else []) + (["equal"] if equal_lengths else []) +
                        (["angle"] if angles else []) +
                        (["horizontal"] if horizontal else []) + (["vertical"] if vertical else []) +
                        [item.get("kind") for item in constraints if item.get("kind") in ("parallel", "perpendicular")]),
                    "origin_locked": False, "status": None}
        mapping = self._SKETCH_DIMENSIONS.get(sketch.kind)
        if mapping is None:
            raise ValueError("حل‌گر برای این نوع اسکچ پشتیبانی نمی‌شود.")
        status = self.sketch_constraint_status(sketch_id)
        if status["over_constrained"]:
            raise ValueError("اسکچ دارای قیود متناقض است و قابل حل نیست.")
        values = {}
        for item in sketch.constraints:
            dimension = item.get("dimension")
            if dimension not in mapping:
                continue
            canonical = "radius" if dimension == "diameter" else dimension
            value = float(item["value"])
            if canonical in values and not math.isclose(values[canonical], value, rel_tol=0.0, abs_tol=1e-9):
                raise ValueError(f"قیود {canonical} با یکدیگر تعارض دارند.")
            values[canonical] = value / 2.0 if dimension == "diameter" else value
        parameters = {mapping[dimension]: value for dimension, value in values.items()}
        origin_locked = any(item.get("kind") == "coincident_origin" for item in sketch.constraints)
        if origin_locked:
            parameters["center_x"] = 0.0
            parameters["center_y"] = 0.0
        if sketch.kind in ("sketch_circle", "sketch_rectangle"):
            def assign(key: str, value: float) -> None:
                if key in parameters and not math.isclose(parameters[key], value, rel_tol=0.0, abs_tol=1e-9):
                    raise ValueError("قیود رابطه‌ای دایره با قیود ابعادی تعارض دارند.")
                parameters[key] = value
            for item in sketch.constraints:
                relation = item.get("kind")
                if relation != "symmetric" and sketch.kind != "sketch_circle":
                    continue
                if relation not in ("symmetric", "concentric", "equal", "tangent", "internal_tangent"):
                    continue
                target = self.get_feature(item.get("target_id"))
                if target.kind != sketch.kind:
                    raise ValueError("هدف قید رابطه‌ای باید از نوع همان اسکچ باشد.")
                q = target.parameters
                cx, cy = float(q.get("center_x", 0.0)), float(q.get("center_y", 0.0))
                if relation == "symmetric":
                    axis = item.get("axis", "vertical")
                    if axis not in ("vertical", "horizontal"):
                        raise ValueError("محور قید تقارن نامعتبر است.")
                    assign("center_x", -cx if axis == "vertical" else cx)
                    assign("center_y", cy if axis == "vertical" else -cy)
                    assign("x", float(q["x"]))
                    if sketch.kind == "sketch_rectangle":
                        assign("y", float(q["y"]))
                elif sketch.kind == "sketch_circle":
                    radius = float(q["x"])
                    if relation == "concentric":
                        assign("center_x", cx)
                        assign("center_y", cy)
                    elif relation == "equal":
                        assign("x", radius)
                    else:
                        ax = float(sketch.parameters.get("center_x", 0.0))-cx
                        ay = float(sketch.parameters.get("center_y", 0.0))-cy
                        distance = math.hypot(ax, ay)
                        if distance <= 1e-9:
                            ax, ay, distance = 1.0, 0.0, 1.0
                        own_radius = float(parameters.get("x", sketch.parameters["x"]))
                        if relation == "internal_tangent":
                            offset = abs(own_radius-radius)
                            if offset <= 1e-9:
                                raise ValueError("مماس داخلی برای دو دایره هم‌شعاع تعریف نمی‌شود.")
                        else:
                            offset = own_radius+radius
                        assign("center_x", cx + ax/distance*offset)
                        assign("center_y", cy + ay/distance*offset)
        changed = any(not math.isclose(float(sketch.parameters.get(key, 0.0)), value,
                                       rel_tol=0.0, abs_tol=1e-9)
                      for key, value in parameters.items())
        if changed:
            self._checkpoint()
            sketch.parameters.update(parameters)
            self._refresh_sketch_dependents(sketch)
        return {"solved": True, "applied_dimensions": sorted(
                    list(values) + (["symmetric"] if any(
                        item.get("kind") == "symmetric" for item in sketch.constraints) else [])),
                "origin_locked": origin_locked, "status": self.sketch_constraint_status(sketch_id)}

    def sketch_constraint_status(self, sketch_id: str) -> dict[str, Any]:
        sketch = self.get_feature(sketch_id)
        dimensions = self._SKETCH_DIMENSIONS.get(sketch.kind)
        if dimensions is None:
            raise ValueError("این ویژگی اسکچ قابل قیدگذاری نیست.")
        required = len(set(dimensions.values()))
        origin_locked = any(item.get("kind") == "coincident_origin"
                             for item in sketch.constraints)
        constrained_dimensions = {
            "radius" if item.get("dimension") == "diameter" else item.get("dimension")
            for item in sketch.constraints if item.get("dimension") in dimensions
        }
        if origin_locked:
            constrained_dimensions.update(("center_x", "center_y"))
        constrained = len(constrained_dimensions)
        remaining = max(0, required - constrained)
        conflicts = []
        values_by_dimension = {}
        for item in sketch.constraints:
            dimension = item.get("dimension")
            if dimension in dimensions:
                canonical = "radius" if dimension == "diameter" else dimension
                value = float(item.get("value"))
                if canonical in values_by_dimension and not math.isclose(
                        values_by_dimension[canonical], value, rel_tol=0.0, abs_tol=1e-9):
                    conflicts.append(f"قیدهای متناقض برای {canonical}")
                values_by_dimension[canonical] = value
        if origin_locked:
            for axis in ("center_x", "center_y"):
                if axis in values_by_dimension and abs(values_by_dimension[axis]) > 1e-9:
                    conflicts.append(f"قید مبدأ با مقدار {axis} تعارض دارد")
        over_constrained = bool(conflicts)
        return {"constrained": constrained, "required": required,
                "remaining": remaining,
                "fully_constrained": remaining == 0 and not over_constrained,
                "under_constrained": remaining > 0 and not over_constrained,
                "over_constrained": over_constrained, "conflicts": conflicts}

    def _refresh_sketch_dependents(self, sketch: Feature) -> None:
        feature_id = sketch.id
        if sketch.kind == "sketch_rectangle":
            w, h = float(sketch.parameters["x"]), float(sketch.parameters["y"])
            cx = float(sketch.parameters.get("center_x", 0.0))
            cy = float(sketch.parameters.get("center_y", 0.0))
            profile = (list(sketch.profile) if sketch.profile else
                       [(cx-w/2, cy-h/2), (cx+w/2, cy-h/2),
                        (cx+w/2, cy+h/2), (cx-w/2, cy+h/2)])
            for dependent in self.features:
                if dependent.source_id == feature_id and dependent.kind in ("extrude", "revolve", "pocket"):
                    dependent.parameters["x"], dependent.parameters["y"] = w, h
                    if dependent.kind == "revolve":
                        dependent.parameters["axis_x"] = cx - w / 2.0
                    dependent.profile = list(profile)
                if dependent.kind == "loft" and feature_id in dependent.parameters.get("section_ids", []):
                    self._refresh_loft(dependent)
        elif sketch.kind == "sketch_circle":
            for dependent in self.features:
                if dependent.kind == "hole" and dependent.source_id == feature_id:
                    dependent.parameters["x"] = float(sketch.parameters["x"])
                    dependent.parameters["center_x"] = float(sketch.parameters.get("center_x", 0.0))
                    dependent.parameters["center_y"] = float(sketch.parameters.get("center_y", 0.0))
                if dependent.kind == "loft" and feature_id in dependent.parameters.get("section_ids", []):
                    self._refresh_loft(dependent)
        elif sketch.kind in ("sketch_polygon", "sketch_ellipse"):
            # Polygon profiles are supported by Pad/Extrude; preserve the exact
            # vertex topology while propagating translated coordinates downstream.
            profile = [(float(x), float(y)) for x, y in (sketch.profile or [])]
            for dependent in self.features:
                if dependent.source_id == feature_id and dependent.kind == "extrude":
                    dependent.profile = list(profile)

    def update_feature(self, feature_id: str, parameters: dict[str, Any]) -> None:
        """Edit supported feature parameters with validation before changing history."""
        feature = self.get_feature(feature_id)
        if not isinstance(parameters, dict) or not parameters:
            raise ValueError("پارامترهای ویرایش خالی یا نامعتبر هستند.")

        editable_by_kind = {
            "box": {"x", "y", "z"},
            "sketch_rectangle": {"x", "y", "z", "center_x", "center_y", "elevation"},
            "sketch_circle": {"x", "z", "center_x", "center_y", "elevation"},
            "extrude": {"x", "y", "z"},
            "revolve": {"angle"},
            "pocket": {"x", "y", "z"},
            "hole": {"x", "z", "center_x", "center_y"},
            "fillet": {"radius"},
            "chamfer": {"distance"},
            "linear_pattern": {"count", "spacing", "axis"},
            "circular_pattern": {"count", "angle_degrees", "axis"},
            "rectangular_pattern": {"count_x", "count_y", "spacing_x", "spacing_y"},
            "mirror": {"plane", "offset"},
        }
        allowed = editable_by_kind.get(feature.kind, set())
        unknown = set(parameters) - allowed
        if unknown:
            raise ValueError("این پارامترها برای ویرایش این قابلیت پشتیبانی نمی‌شوند: " + ", ".join(sorted(unknown)))

        validated: dict[str, Any] = {}
        for key, value in parameters.items():
            if key == "z" and feature.kind in ("sketch_rectangle", "sketch_circle"):
                try:
                    legacy_z = float(value)
                except (TypeError, ValueError, OverflowError) as exc:
                    raise ValueError("مقدار z در اسکچ باید صفر باشد؛ برای جابه‌جایی ارتفاع از elevation استفاده کنید.") from exc
                if not math.isfinite(legacy_z) or abs(legacy_z) > 1e-9:
                    raise ValueError("مقدار z در اسکچ باید صفر باشد؛ برای جابه‌جایی ارتفاع از elevation استفاده کنید.")
                validated[key] = 0.0
                continue
            if key == "axis" and feature.kind == "circular_pattern":
                if value not in ("X", "Y", "Z"):
                    raise ValueError("محور الگوی دورانی باید X، Y یا Z باشد.")
                validated[key] = value
                continue
            if key == "plane" and feature.kind == "mirror":
                if value not in ("XY", "XZ", "YZ"):
                    raise ValueError("صفحه آینه باید XY، XZ یا YZ باشد.")
                validated[key] = value
                continue
            if (feature.kind in ("linear_pattern", "circular_pattern", "rectangular_pattern")
                    and key in ("count", "count_x", "count_y") and isinstance(value, bool)):
                raise ValueError("تعداد نمونه‌های الگو باید یک عدد صحیح باشد.")
            try:
                numeric = float(value)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(f"مقدار پارامتر {key} باید عددی معتبر باشد.") from exc
            if not math.isfinite(numeric):
                raise ValueError(f"مقدار پارامتر {key} باید محدود و معتبر باشد.")
            if key not in ("center_x", "center_y", "elevation", "offset") and numeric <= 0:
                raise ValueError(f"مقدار {key} باید بزرگ‌تر از صفر باشد.")
            validated[key] = numeric

        if feature.kind in ("pocket", "hole") and feature.source_id:
            source_sketch = self.get_feature(feature.source_id)
            dimensions = ({"x": "width", "y": "height"} if feature.kind == "pocket"
                          else {"x": "radius", "center_x": "center_x", "center_y": "center_y"})
            constrained_dimensions = {
                item.get("dimension"): float(item.get("value"))
                for item in source_sketch.constraints
            }
            for key, dimension in dimensions.items():
                if key in validated and dimension in constrained_dimensions:
                    if abs(validated[key] - constrained_dimensions[dimension]) > 1e-9:
                        raise ValueError(
                            f"بُعد {dimension} اسکچ با قید اندازه‌گذاری کنترل می‌شود؛ ابتدا قید را ویرایش یا حذف کنید."
                        )

        if feature.kind == "extrude" and feature.source_id:
            source_sketch = self.get_feature(feature.source_id)
            constrained_dimensions = {
                item.get("dimension"): float(item.get("value"))
                for item in source_sketch.constraints
                if item.get("dimension") in ("width", "height")
            }
            for key, dimension in (("x", "width"), ("y", "height")):
                if key in validated and dimension in constrained_dimensions:
                    if abs(validated[key] - constrained_dimensions[dimension]) > 1e-9:
                        raise ValueError(f"بُعد {dimension} اسکچ با قید اندازه‌گذاری کنترل می‌شود؛ ابتدا قید را ویرایش یا حذف کنید.")

        if feature.kind in ("linear_pattern", "circular_pattern") and "count" in validated:
            if not validated["count"].is_integer() or not 2 <= validated["count"] <= 100:
                raise ValueError("تعداد نمونه‌های الگو باید عدد صحیحی بین ۲ تا ۱۰۰ باشد.")
        if feature.kind == "circular_pattern" and "angle_degrees" in validated:
            if not 0.0 < validated["angle_degrees"] <= 360.0:
                raise ValueError("زاویه الگوی دورانی باید بزرگ‌تر از صفر و حداکثر ۳۶۰ درجه باشد.")
        if feature.kind == "rectangular_pattern":
            current_counts = {
                "count_x": float(feature.parameters["count_x"]),
                "count_y": float(feature.parameters["count_y"]),
            }
            current_counts.update({key: validated[key] for key in ("count_x", "count_y") if key in validated})
            if any(not value.is_integer() or not 1 <= value <= 100 for value in current_counts.values()):
                raise ValueError("تعداد نمونه‌های هر جهت باید عدد صحیحی بین ۱ تا ۱۰۰ باشد.")
            if current_counts["count_x"] * current_counts["count_y"] < 2 or current_counts["count_x"] * current_counts["count_y"] > 100:
                raise ValueError("تعداد کل نمونه‌های الگوی مستطیلی باید بین ۲ تا ۱۰۰ باشد.")
            for key, count_key in (("spacing_x", "count_x"), ("spacing_y", "count_y")):
                spacing = validated.get(key, float(feature.parameters[key]))
                if current_counts[count_key] > 1 and spacing <= 0:
                    raise ValueError("فاصله هر جهت فعال باید بزرگ‌تر از صفر باشد.")
        if feature.kind == "revolve" and "angle" in validated and abs(validated["angle"] - 360.0) > 1e-7:
            raise ValueError("در این نسخه فقط دوران کامل ۳۶۰ درجه پشتیبانی می‌شود.")

        self._checkpoint()
        feature.parameters.update(validated)

        if feature.kind in self._SKETCH_DIMENSIONS:
            mapping = self._SKETCH_DIMENSIONS[feature.kind]
            for constraint in feature.constraints:
                dimension = constraint.get("dimension")
                if dimension in mapping:
                    value = float(constraint["value"])
                    feature.parameters[mapping[dimension]] = value / 2.0 if dimension == "diameter" else value
            self._refresh_sketch_dependents(feature)

        elif feature.kind == "sketch_rectangle":
            # The sketch refresh above also updates every dependent profile.
            pass

        elif feature.kind == "pocket" and feature.source_id:
            sketch = self.get_feature(feature.source_id)
            if "x" in validated:
                sketch.parameters["x"] = validated["x"]
            if "y" in validated:
                sketch.parameters["y"] = validated["y"]
            self._refresh_sketch_dependents(sketch)

        elif feature.kind == "hole" and feature.source_id:
            sketch = self.get_feature(feature.source_id)
            for key in ("x", "center_x", "center_y"):
                if key in validated:
                    sketch.parameters[key] = validated[key]
            self._refresh_sketch_dependents(sketch)

        elif feature.kind == "extrude" and feature.source_id:
            source_sketch = self.get_feature(feature.source_id)
            if "x" in validated:
                source_sketch.parameters["x"] = validated["x"]
            if "y" in validated:
                source_sketch.parameters["y"] = validated["y"]
            if "x" in validated or "y" in validated:
                self._refresh_sketch_dependents(source_sketch)
            new_top = self._top_z(feature)
            for dependent in self.features:
                if dependent.target_id == feature_id and dependent.kind in ("pocket", "hole"):
                    dependent.parameters["base_top_z"] = new_top

        elif feature.kind == "box":
            new_top = self._top_z(feature)
            for dependent in self.features:
                if dependent.target_id == feature_id and dependent.kind in ("pocket", "hole"):
                    dependent.parameters["base_top_z"] = new_top

    def _refresh_loft(self, loft: Feature) -> None:
        """Rebuild dependent Loft sections after any source sketch edit."""
        sections = [self.get_feature(section_id) for section_id in loft.parameters.get("section_ids", [])]
        ordered = sorted(sections, key=lambda section: float(section.parameters.get("elevation", 0.0)))
        loft.parameters["section_ids"] = [section.id for section in ordered]
        sample_rectangle = any(section.kind == "sketch_circle" for section in ordered)
        loft.parameters["sections"] = [_loft_profile(section, sample_rectangle=sample_rectangle) for section in ordered]
        loft.parameters["heights"] = [float(section.parameters.get("elevation", 0.0)) for section in ordered]

    def set_material(self, feature_id: str, material: str | None = None,
                     density_kg_m3: float | None = None,
                     body_index: int | None = None) -> None:
        """Assign material to a solid feature or one body inside an imported STEP."""
        if material is not None and density_kg_m3 is not None:
            raise ValueError("ماده و چگالی مستقیم را هم‌زمان مشخص نکنید.")
        feature = self.get_feature(feature_id)
        solid_kinds = {"box", "extrude", "loft", "revolve", "imported_step"}
        if feature.kind not in solid_kinds:
            raise ValueError("تخصیص ماده فقط برای ویژگی‌های تولیدکننده حجم پشتیبانی می‌شود.")
        if body_index is not None:
            if feature.kind != "imported_step":
                raise ValueError("شماره بدنه فقط برای فایل STEP واردشده قابل استفاده است.")
            if isinstance(body_index, bool) or not isinstance(body_index, int) or body_index < 0:
                raise ValueError("شماره بدنه باید عدد صحیح صفر یا بزرگ‌تر باشد.")
        assignment = {}
        if material is not None:
            from .materials import get_material
            selected = get_material(material)
            assignment = {"material": selected.key}
        elif density_kg_m3 is not None:
            if isinstance(density_kg_m3, bool):
                raise ValueError("چگالی باید عددی مثبت و متناهی بر حسب kg/m³ باشد.")
            try:
                density = float(density_kg_m3)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError("چگالی باید عددی مثبت و متناهی بر حسب kg/m³ باشد.") from exc
            if not math.isfinite(density) or density <= 0:
                raise ValueError("چگالی باید عددی مثبت و متناهی بر حسب kg/m³ باشد.")
            assignment = {"density_kg_m3": density}
        self._checkpoint()
        if body_index is None:
            feature.parameters.pop("material", None)
            feature.parameters.pop("density_kg_m3", None)
            feature.parameters.update(assignment)
            feature.parameters.pop("body_materials", None)
        else:
            body_materials = dict(feature.parameters.get("body_materials", {}))
            body_key = str(body_index)
            if assignment:
                body_materials[body_key] = assignment
            else:
                body_materials.pop(body_key, None)
            feature.parameters["body_materials"] = body_materials


    def trim_sketch_line(self, feature_id: str, click_x: float, click_y: float) -> list[str]:
        """Remove the clicked interval between intersections with coplanar lines."""
        feature = self.get_feature(feature_id)
        if feature.kind != "sketch_line":
            raise ValueError("برای Trim فعلاً یک خط مستقیم اسکچ را انتخاب کنید.")
        try:
            cx, cy = float(click_x), float(click_y)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("مختصات نقطه Trim معتبر نیست.") from exc
        if not math.isfinite(cx) or not math.isfinite(cy):
            raise ValueError("مختصات نقطه Trim باید متناهی باشد.")
        p = feature.parameters
        ax, ay = float(p["start_x"]), float(p["start_y"])
        bx, by = float(p["end_x"]), float(p["end_y"])
        dx, dy = bx - ax, by - ay
        length2 = dx * dx + dy * dy
        if length2 <= 1e-18:
            raise ValueError("خط انتخاب‌شده طول معتبری ندارد.")
        click_t = ((cx - ax) * dx + (cy - ay) * dy) / length2
        projected = (ax + click_t * dx, ay + click_t * dy)
        if click_t < -1e-8 or click_t > 1.0 + 1e-8 or math.hypot(projected[0]-cx, projected[1]-cy) > max(1.0, math.sqrt(length2)*0.02):
            raise ValueError("نقطه انتخاب‌شده روی خط یا نزدیک آن نیست.")
        plane = p.get("plane", "XY")
        elevation = float(p.get("elevation", 0.0))
        intersections = []
        for other in self.features:
            if other.id == feature.id or not other.visible or other.kind != "sketch_line":
                continue
            q = other.parameters
            if q.get("plane", "XY") != plane or abs(float(q.get("elevation", 0.0))-elevation) > 1e-8:
                continue
            c = (float(q["start_x"]), float(q["start_y"]))
            d = (float(q["end_x"]), float(q["end_y"]))
            ex, ey = d[0]-c[0], d[1]-c[1]
            denominator = dx*ey-dy*ex
            if abs(denominator) <= 1e-10:
                continue
            t = ((c[0]-ax)*ey-(c[1]-ay)*ex)/denominator
            u = ((c[0]-ax)*dy-(c[1]-ay)*dx)/denominator
            if 1e-8 < t < 1.0-1e-8 and -1e-8 <= u <= 1.0+1e-8:
                intersections.append(t)
        cuts = [0.0] + sorted(set(round(value, 12) for value in intersections)) + [1.0]
        if len(cuts) <= 2:
            raise ValueError("هیچ تقاطع داخلی برای برش این خط پیدا نشد.")
        interval = next((i for i in range(len(cuts)-1)
                         if cuts[i]-1e-8 <= click_t <= cuts[i+1]+1e-8), None)
        if interval is None:
            raise ValueError("بخش انتخاب‌شده برای Trim مشخص نشد.")
        retained = []
        if interval > 0:
            retained.append((cuts[0], cuts[interval]))
        if interval < len(cuts)-2:
            retained.append((cuts[interval+1], cuts[-1]))
        original_index = self.features.index(feature)
        self._checkpoint()
        self.features.pop(original_index)
        created_ids = []
        for index, (t0, t1) in enumerate(retained):
            start = (ax+t0*dx, ay+t0*dy)
            end = (ax+t1*dx, ay+t1*dy)
            if math.hypot(end[0]-start[0], end[1]-start[1]) <= 1e-9:
                continue
            params = {"start_x": start[0], "start_y": start[1],
                      "end_x": end[0], "end_y": end[1],
                      "plane": plane, "elevation": elevation}
            if index == 0:
                feature.parameters.update(params)
                piece = feature
            else:
                piece = Feature(
                    f"feature-{uuid.uuid4().hex[:12]}", "sketch_line",
                    f"خط Trim شده {sum(f.kind == 'sketch_line' for f in self.features)+1}",
                    params)
            self.features.insert(original_index + index, piece)
            created_ids.append(piece.id)
        self._refresh_sketch_dependents(feature)
        return created_ids

    def extend_sketch_line(self, feature_id: str, endpoint: str,
                           target_feature_id: str) -> float:
        """Extend one endpoint of a sketch line to an intersecting coplanar line segment."""
        line = self.get_feature(feature_id)
        target = self.get_feature(target_feature_id)
        if line.kind != "sketch_line" or target.kind != "sketch_line" or line.id == target.id:
            raise ValueError("برای Extend باید دو خط مستقیم متفاوت انتخاب شوند.")
        if endpoint not in ("start", "end"):
            raise ValueError("انتهای خط باید start یا end باشد.")
        p, q = line.parameters, target.parameters
        if p.get("plane", "XY") != q.get("plane", "XY") or abs(float(p.get("elevation", 0.0))-float(q.get("elevation", 0.0))) > 1e-8:
            raise ValueError("دو خط باید روی یک صفحه و ارتفاع باشند.")
        ax, ay = float(p["start_x"]), float(p["start_y"])
        bx, by = float(p["end_x"]), float(p["end_y"])
        cx, cy = float(q["start_x"]), float(q["start_y"])
        dx, dy = float(q["end_x"])-cx, float(q["end_y"])-cy
        vx, vy = bx-ax, by-ay
        if math.hypot(vx, vy) <= 1e-12 or math.hypot(dx, dy) <= 1e-12:
            raise ValueError("خط انتخاب‌شده طول معتبر ندارد.")
        denominator = vx*dy-vy*dx
        if abs(denominator) <= 1e-10:
            raise ValueError("خطوط موازی‌اند و نقطه امتداد ندارند.")
        t = ((cx-ax)*dy-(cy-ay)*dx)/denominator
        u = ((cx-ax)*vy-(cy-ay)*vx)/denominator
        if not -1e-8 <= u <= 1.0+1e-8:
            raise ValueError("امتداد خط به قطعه هدف نمی‌رسد.")
        if endpoint == "start" and t >= -1e-8:
            raise ValueError("نقطه تقاطع در سمت امتداد ابتدای خط نیست.")
        if endpoint == "end" and t <= 1.0+1e-8:
            raise ValueError("نقطه تقاطع در سمت امتداد انتهای خط نیست.")
        ix, iy = ax+t*vx, ay+t*vy
        self._checkpoint()
        if endpoint == "start":
            p["start_x"], p["start_y"] = ix, iy
        else:
            p["end_x"], p["end_y"] = ix, iy
        self._refresh_sketch_dependents(line)
        return t

    def rotate_sketch(self, feature_id: str, angle_degrees: float,
                      center_x: float = 0.0, center_y: float = 0.0) -> None:
        """Rotate editable sketch geometry around a supplied 2D pivot."""
        feature = self.get_feature(feature_id)
        supported = {"sketch_line", "sketch_polyline", "sketch_spline",
                     "sketch_polygon", "sketch_ellipse", "sketch_arc", "sketch_circle",
                     "sketch_rectangle"}
        if feature.kind not in supported:
            raise ValueError("چرخش این نوع اسکچ هنوز پشتیبانی نمی‌شود.")
        try:
            angle, ox, oy = float(angle_degrees), float(center_x), float(center_y)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("زاویه و مرکز چرخش باید عددی باشند.") from exc
        if not all(math.isfinite(v) for v in (angle, ox, oy)):
            raise ValueError("زاویه و مرکز چرخش باید متناهی باشند.")
        if abs(angle) <= 1e-12:
            return
        if any(item.get("kind") == "coincident_origin" for item in feature.constraints):
            raise ValueError("این اسکچ دارای قید مبدأ است؛ ابتدا قید را حذف کنید.")
        radians = math.radians(angle)
        cosine, sine = math.cos(radians), math.sin(radians)
        def rotate_point(point):
            x, y = float(point[0])-ox, float(point[1])-oy
            return (ox+x*cosine-y*sine, oy+x*sine+y*cosine)
        p = feature.parameters
        self._checkpoint()
        if feature.kind == "sketch_line":
            start = rotate_point((p["start_x"], p["start_y"]))
            end = rotate_point((p["end_x"], p["end_y"]))
            p.update({"start_x": start[0], "start_y": start[1],
                      "end_x": end[0], "end_y": end[1]})
        elif feature.kind in {"sketch_polyline", "sketch_spline"}:
            points = [rotate_point(point) for point in p.get("points", [])]
            p["points"] = [list(point) for point in points]
            feature.profile = list(points)
        else:
            original_center = (float(p.get("center_x", 0.0)), float(p.get("center_y", 0.0)))
            center = rotate_point(original_center)
            if feature.kind == "sketch_rectangle" and not feature.profile:
                width, height = float(p["x"]), float(p["y"])
                feature.profile = [(original_center[0]-width/2, original_center[1]-height/2),
                                   (original_center[0]+width/2, original_center[1]-height/2),
                                   (original_center[0]+width/2, original_center[1]+height/2),
                                   (original_center[0]-width/2, original_center[1]+height/2)]
            p["center_x"], p["center_y"] = center
            if feature.kind in {"sketch_polygon", "sketch_ellipse", "sketch_rectangle"}:
                p["rotation_degrees"] = float(p.get("rotation_degrees", 0.0)) + angle
            if feature.kind == "sketch_arc":
                p["start_angle_degrees"] = float(p.get("start_angle_degrees", 0.0)) + angle
                p["end_angle_degrees"] = float(p.get("end_angle_degrees", 0.0)) + angle
            if feature.profile:
                feature.profile = [rotate_point(point) for point in feature.profile]
        self._refresh_sketch_dependents(feature)


    def offset_sketch(self, feature_id: str, distance: float) -> Feature:
        """Create an independent parallel offset of a closed planar sketch."""
        source = self.get_feature(feature_id)
        if source.kind not in {"sketch_rectangle", "sketch_polygon",
                               "sketch_ellipse", "sketch_circle"}:
            raise ValueError("Offset فقط برای پروفایل بسته مستطیل، چندضلعی، بیضی یا دایره پشتیبانی می‌شود.")
        try:
            amount = float(distance)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("فاصله Offset باید عددی معتبر باشد.") from exc
        if not math.isfinite(amount) or abs(amount) <= 1e-12:
            raise ValueError("فاصله Offset باید متناهی و غیرصفر باشد.")
        params = json.loads(json.dumps(source.parameters))
        profile = None
        kind = source.kind
        if source.kind == "sketch_circle":
            radius = float(params["x"]) + amount
            if radius <= 1e-9:
                raise ValueError("Offset داخلی از شعاع دایره بزرگ‌تر است.")
            params["x"] = radius
        else:
            if source.kind == "sketch_rectangle":
                cx, cy = float(params.get("center_x", 0.0)), float(params.get("center_y", 0.0))
                width, height = float(params["x"]), float(params["y"])
                points = [(cx-width/2, cy-height/2), (cx+width/2, cy-height/2),
                          (cx+width/2, cy+height/2), (cx-width/2, cy+height/2)]
                kind = "sketch_polygon"
                params = {"sides": 4, "plane": params.get("plane", "XY"),
                          "elevation": float(params.get("elevation", 0.0)),
                          "center_x": cx, "center_y": cy, "radius": 0.0}
            else:
                points = [(float(x), float(y)) for x, y in (source.profile or [])]
            if len(points) < 3:
                raise ValueError("پروفایل بسته برای Offset معتبر نیست.")
            area2 = sum(points[i][0]*points[(i+1)%len(points)][1] -
                        points[(i+1)%len(points)][0]*points[i][1]
                        for i in range(len(points)))
            if abs(area2) <= 1e-9:
                raise ValueError("مساحت پروفایل برای Offset کافی نیست.")
            orientation = 1.0 if area2 > 0 else -1.0
            shifted = []
            for index, vertex in enumerate(points):
                previous = points[index-1]
                following = points[(index+1) % len(points)]
                incoming = (vertex[0]-previous[0], vertex[1]-previous[1])
                outgoing = (following[0]-vertex[0], following[1]-vertex[1])
                lengths = (math.hypot(*incoming), math.hypot(*outgoing))
                if min(lengths) <= 1e-9:
                    raise ValueError("پروفایل دارای ضلع با طول صفر است.")
                normals = [(orientation*edge[1]/length, -orientation*edge[0]/length)
                           for edge, length in zip((incoming, outgoing), lengths)]
                p1 = (vertex[0]+amount*normals[0][0], vertex[1]+amount*normals[0][1])
                p2 = (vertex[0]+amount*normals[1][0], vertex[1]+amount*normals[1][1])
                cross = incoming[0]*outgoing[1]-incoming[1]*outgoing[0]
                if abs(cross) <= 1e-10:
                    raise ValueError("Offset در رأس‌های هم‌خط یا موازی پایدار نیست.")
                delta = (p2[0]-p1[0], p2[1]-p1[1])
                factor = (delta[0]*outgoing[1]-delta[1]*outgoing[0])/cross
                shifted.append((p1[0]+factor*incoming[0], p1[1]+factor*incoming[1]))
            new_area2 = sum(shifted[i][0]*shifted[(i+1)%len(shifted)][1] -
                            shifted[(i+1)%len(shifted)][0]*shifted[i][1]
                            for i in range(len(shifted)))
            if abs(new_area2) <= 1e-8 or new_area2*area2 <= 0:
                raise ValueError("فاصله Offset پروفایل را فرو می‌ریزد یا جهت آن را معکوس می‌کند.")
            profile = shifted
            if kind == "sketch_polygon":
                params["sides"] = len(profile)
                params["center_x"] = sum(p[0] for p in profile)/len(profile)
                params["center_y"] = sum(p[1] for p in profile)/len(profile)
        clone = Feature(f"feature-{uuid.uuid4().hex[:12]}", kind,
                        f"{source.name} - Offset", params,
                        visible=True, profile=profile, constraints=[])
        self._checkpoint()
        self.features.insert(self.features.index(source)+1, clone)
        return clone

    def duplicate_sketch(self, feature_id: str, delta_x: float = 0.0,
                         delta_y: float = 0.0) -> Feature:
        """Create an independent translated copy of a sketch entity."""
        source = self.get_feature(feature_id)
        if not source.kind.startswith("sketch_"):
            raise ValueError("فقط اجزای Sketch قابل کپی هستند.")
        try:
            dx, dy = float(delta_x), float(delta_y)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("فاصله کپی باید عددی باشد.") from exc
        if not math.isfinite(dx) or not math.isfinite(dy):
            raise ValueError("فاصله کپی باید متناهی باشد.")
        if abs(dx) <= 1e-12 and abs(dy) <= 1e-12:
            raise ValueError("برای جلوگیری از هم‌پوشانی، فاصله کپی نباید صفر باشد.")
        clone = Feature(
            f"feature-{uuid.uuid4().hex[:12]}", source.kind,
            f"{source.name} - کپی",
            json.loads(json.dumps(source.parameters)),
            visible=source.visible, profile=list(source.profile) if source.profile is not None else None,
            constraints=[])
        params = clone.parameters
        if clone.kind in {"sketch_rectangle", "sketch_circle", "sketch_polygon",
                          "sketch_ellipse", "sketch_arc"}:
            params["center_x"] = float(params.get("center_x", 0.0)) + dx
            params["center_y"] = float(params.get("center_y", 0.0)) + dy
        elif clone.kind == "sketch_line":
            for key, delta in (("start_x", dx), ("end_x", dx),
                               ("start_y", dy), ("end_y", dy)):
                params[key] = float(params[key]) + delta
        else:
            params["points"] = [[float(point[0])+dx, float(point[1])+dy]
                                for point in params.get("points", [])]
        if clone.profile is not None:
            clone.profile = [(x+dx, y+dy) for x, y in clone.profile]
        self._checkpoint()
        self.features.insert(self.features.index(source)+1, clone)
        return clone

    def translate_sketch(self, feature_id: str, delta_x: float, delta_y: float) -> None:
        """Move a sketch entity in its own 2D plane and refresh dependent features."""
        feature = self.get_feature(feature_id)
        if feature.kind not in {"sketch_rectangle", "sketch_circle", "sketch_polygon", "sketch_ellipse",
                                "sketch_arc", "sketch_line", "sketch_polyline", "sketch_spline"}:
            raise ValueError("فقط هندسه اسکچ قابل جابه‌جایی است.")
        try:
            dx, dy = float(delta_x), float(delta_y)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("مقدار جابه‌جایی باید عددی معتبر باشد.") from exc
        if not math.isfinite(dx) or not math.isfinite(dy):
            raise ValueError("مقدار جابه‌جایی باید متناهی باشد.")
        if math.hypot(dx, dy) <= 1e-12:
            return
        if any(item.get("kind") == "coincident_origin" for item in feature.constraints):
            raise ValueError("این اسکچ دارای قید مبدأ است؛ برای حفظ قید، ابتدا آن را حذف کنید.")
        self._checkpoint()
        params = feature.parameters
        if feature.kind in {"sketch_rectangle", "sketch_circle", "sketch_polygon", "sketch_ellipse", "sketch_arc"}:
            params["center_x"] = float(params.get("center_x", 0.0)) + dx
            params["center_y"] = float(params.get("center_y", 0.0)) + dy
            if feature.kind in {"sketch_rectangle", "sketch_polygon", "sketch_ellipse", "sketch_arc"} and feature.profile:
                feature.profile = [(x + dx, y + dy) for x, y in feature.profile]
        elif feature.kind == "sketch_line":
            for key, delta in (("start_x", dx), ("end_x", dx), ("start_y", dy), ("end_y", dy)):
                params[key] = float(params[key]) + delta
        else:
            points = [[float(point[0]) + dx, float(point[1]) + dy]
                      for point in params.get("points", [])]
            params["points"] = points
            feature.profile = [(x, y) for x, y in points]
        self._refresh_sketch_dependents(feature)

    def delete_feature(self, feature_id: str) -> list[str]:
        """Delete a feature and every downstream feature that depends on it."""
        self.get_feature(feature_id)
        removed = {feature_id}
        changed = True
        while changed:
            changed = False
            for feature in self.features:
                if feature.id not in removed and (
                    feature.source_id in removed or feature.target_id in removed
                    or any(source_id in removed for source_id in feature.parameters.get("section_ids", []))
                ):
                    removed.add(feature.id)
                    changed = True
        removed_in_order = [feature.id for feature in self.features if feature.id in removed]
        self._checkpoint()
        self.features = [feature for feature in self.features if feature.id not in removed]
        return removed_in_order

    def repair_history_references(self, apply: bool = False) -> dict[str, Any]:
        """Suggest or apply deterministic repairs for missing/late solid targets.

        A repair is proposed only when the operation has exactly one preceding
        visible solid candidate. The default is a non-mutating preview.
        """
        solid_kinds = {"box", "imported_step", "extrude", "revolve", "loft",
                       "pocket", "hole", "fillet", "chamfer", "linear_pattern",
                       "circular_pattern", "rectangular_pattern", "mirror"}
        target_required = {"pocket", "hole", "fillet", "chamfer", "linear_pattern",
                           "circular_pattern", "rectangular_pattern", "mirror"}
        proposals = []
        preceding_solids = []
        for feature in self.features:
            if feature.kind in target_required or feature.target_id:
                target = next((item for item in self.features
                               if item.id == feature.target_id), None)
                if target is None or self.features.index(target) >= self.features.index(feature):
                    candidates = [item for item in preceding_solids if item.visible]
                    if len(candidates) == 1:
                        proposals.append({"feature_id": feature.id,
                                          "old_target_id": feature.target_id,
                                          "new_target_id": candidates[0].id,
                                          "status": "repairable"})
                    else:
                        proposals.append({"feature_id": feature.id,
                                          "old_target_id": feature.target_id,
                                          "new_target_id": None,
                                          "status": "ambiguous" if candidates else "no_candidate"})
            if feature.kind in solid_kinds:
                preceding_solids.append(feature)
        if apply:
            repairs = [item for item in proposals if item["status"] == "repairable"]
            if repairs:
                self._checkpoint()
                by_id = {feature.id: feature for feature in self.features}
                for item in repairs:
                    by_id[item["feature_id"]].target_id = item["new_target_id"]
                for item in repairs:
                    item["status"] = "repaired"
        return {"applied": bool(apply), "repair_count": sum(
                    item["status"] == ("repaired" if apply else "repairable")
                    for item in proposals), "proposals": proposals}

    def validate_history(self) -> dict[str, Any]:
        """Check parametric feature references and ordering without rebuilding geometry."""
        issues: list[dict[str, str]] = []
        seen: dict[str, Feature] = {}
        known_kinds = {
            "box", "sketch_rectangle", "sketch_circle", "sketch_polygon", "sketch_ellipse", "sketch_line", "sketch_polyline", "sketch_spline", "sketch_arc", "imported_step",
            "extrude", "revolve", "loft", "pocket", "hole", "fillet",
            "chamfer", "linear_pattern", "circular_pattern",
            "rectangular_pattern", "mirror",
        }
        solid_kinds = {
            "box", "imported_step", "extrude", "revolve", "loft",
            "pocket", "hole", "fillet", "chamfer", "linear_pattern",
            "circular_pattern", "rectangular_pattern", "mirror",
        }
        sketch_sources = {"extrude", "revolve", "pocket", "hole"}
        target_required = {
            "pocket", "hole", "fillet", "chamfer", "linear_pattern",
            "circular_pattern", "rectangular_pattern", "mirror",
        }

        def add(feature, code, message):
            issues.append({
                "feature_id": str(getattr(feature, "id", "")),
                "feature_name": str(getattr(feature, "name", "ویژگی ناشناس")),
                "code": code, "message": message,
            })

        for feature in self.features:
            feature_id = getattr(feature, "id", None)
            if not isinstance(feature_id, str) or not feature_id.strip():
                add(feature, "missing_id", "شناسه ویژگی خالی یا نامعتبر است.")
            elif feature_id in seen:
                add(feature, "duplicate_id", "شناسه این ویژگی تکراری است.")
            else:
                seen[feature_id] = feature
            kind = getattr(feature, "kind", None)
            if kind not in known_kinds:
                add(feature, "unknown_kind", f"نوع ویژگی پشتیبانی نمی‌شود: {kind!r}.")
                continue
            parameters = getattr(feature, "parameters", None)
            if not isinstance(parameters, dict):
                add(feature, "invalid_parameters", "پارامترهای ویژگی باید یک فرهنگ معتبر باشند.")
                parameters = {}
            else:
                # Reject NaN/Infinity before they reach OCCT or poison saved history.
                def check_finite(value, path):
                    if isinstance(value, bool):
                        return
                    if isinstance(value, (int, float)) and not math.isfinite(float(value)):
                        add(feature, "non_finite_parameter", f"پارامتر عددی نامعتبر است: {path}.")
                    elif isinstance(value, dict):
                        for key, nested in value.items():
                            check_finite(nested, f"{path}.{key}")
                    elif isinstance(value, (list, tuple)):
                        for index, nested in enumerate(value):
                            check_finite(nested, f"{path}[{index}]")
                check_finite(parameters, "parameters")
                check_finite(getattr(feature, "profile", None), "profile")

            constraints = getattr(feature, "constraints", None)
            if not isinstance(constraints, list):
                add(feature, "invalid_constraints", "فهرست قیدهای ویژگی باید یک فهرست معتبر باشد.")
            else:
                for constraint_index, constraint in enumerate(constraints):
                    if not isinstance(constraint, dict):
                        add(feature, "invalid_constraint", f"قید شماره {constraint_index + 1} ساختار معتبری ندارد.")
                    else:
                        check_finite(constraint, f"constraints[{constraint_index}]")

            profile = getattr(feature, "profile", None)
            if profile is not None:
                if not isinstance(profile, (list, tuple)) or len(profile) < 3:
                    add(feature, "invalid_profile", "پروفایل ویژگی باید دست‌کم سه نقطه دوبعدی داشته باشد.")
                else:
                    for point_index, point in enumerate(profile):
                        if not isinstance(point, (list, tuple)) or len(point) != 2:
                            add(feature, "invalid_profile_point", f"نقطه شماره {point_index + 1} پروفایل دوبعدی معتبر نیست.")
                            continue
                        try:
                            coordinates = [float(value) for value in point]
                        except (TypeError, ValueError, OverflowError):
                            coordinates = []
                        if len(coordinates) != 2 or not all(math.isfinite(value) for value in coordinates):
                            add(feature, "invalid_profile_point", f"مختصات نقطه شماره {point_index + 1} پروفایل معتبر نیست.")

            target_id = getattr(feature, "target_id", None)
            if kind in target_required and not target_id:
                add(feature, "missing_target", "این عملیات به بدنه هدف نیاز دارد.")
            if target_id:
                target = seen.get(target_id)
                if target is None:
                    add(feature, "missing_or_late_target", "بدنه هدف وجود ندارد یا بعد از این ویژگی قرار گرفته است.")
                elif target.kind not in solid_kinds:
                    add(feature, "invalid_target_kind", "ویژگی هدف یک بدنه سه‌بعدی قابل استفاده نیست.")
                elif not target.visible:
                    add(feature, "hidden_target", "بدنه هدف پنهان است و در بازسازی هندسه شرکت نمی‌کند.")

            source_id = getattr(feature, "source_id", None)
            if kind in sketch_sources:
                source = seen.get(source_id) if source_id else None
                if source is None:
                    add(feature, "missing_sketch", "اسکچ مرجع وجود ندارد یا پیش از این ویژگی تعریف نشده است.")
                elif source.kind not in ("sketch_rectangle", "sketch_circle", "sketch_polygon", "sketch_ellipse"):
                    add(feature, "invalid_sketch", "مرجع این عملیات باید یک اسکچ معتبر باشد.")
            if kind == "loft":
                section_ids = parameters.get("section_ids", [])
                if not isinstance(section_ids, list) or len(section_ids) < 2:
                    add(feature, "invalid_loft_sections", "Loft باید دست‌کم دو شناسه مقطع داشته باشد.")
                else:
                    if len(set(section_ids)) != len(section_ids):
                        add(feature, "duplicate_loft_section", "شناسه مقاطع Loft نباید تکراری باشد.")
                    for section_id in section_ids:
                        section = seen.get(section_id)
                        if section is None:
                            add(feature, "missing_loft_section", f"مقطع Loft پیدا نشد: {section_id!r}.")
                        elif section.kind not in ("sketch_rectangle", "sketch_circle"):
                            add(feature, "invalid_loft_section", f"مقطع Loft از نوع اسکچ نیست: {section_id!r}.")
            if kind in solid_kinds - {"box", "imported_step"} and "target_body_index" in parameters:
                body_index = parameters["target_body_index"]
                if isinstance(body_index, bool) or not isinstance(body_index, int) or body_index < 0:
                    add(feature, "invalid_body_index", "شماره بدنه هدف باید عدد صحیح نامنفی باشد.")

        return {
            "is_valid": not issues, "feature_count": len(self.features),
            "issue_count": len(issues), "issues": issues,
        }

    def get_feature(self, feature_id: str) -> Feature:
        for feature in self.features:
            if feature.id == feature_id:
                return feature
        raise KeyError(feature_id)

    def undo(self) -> bool:
        if not self._undo:
            return False
        self._redo.append(self._state())
        self._restore(self._undo.pop())
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        self._undo.append(self._state())
        self._restore(self._redo.pop())
        return True

    def _restore(self, state: dict[str, Any]) -> None:
        self.name = state["name"]
        self.features = [_feature_from_dict(f) for f in state["features"]]

    def save(self, path: str | Path, *, update_file_path: bool = True) -> None:
        """Atomically write a native project; optionally preserve the active document path."""
        target = Path(path).expanduser()
        payload = {"format": self.FORMAT, "version": self.VERSION, **self._state()}
        serialized = json.dumps(payload, ensure_ascii=False, indent=2)
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="\n",
                dir=str(target.parent), prefix=f".{target.name}.",
                suffix=".tmp", delete=False,
            ) as temporary:
                temporary_path = Path(temporary.name)
                temporary.write(serialized)
                temporary.flush()
                os.fsync(temporary.fileno())
            os.replace(temporary_path, target)
            temporary_path = None
        finally:
            if temporary_path is not None:
                try:
                    temporary_path.unlink(missing_ok=True)
                except OSError:
                    pass
        if update_file_path:
            self.file_path = str(target)

    @classmethod
    def load(cls, path: str | Path) -> "Document":
        source = Path(path)
        payload = json.loads(source.read_text(encoding="utf-8"))
        if payload.get("format") != cls.FORMAT or payload.get("version") != cls.VERSION:
            raise ValueError("قالب یا نسخه فایل فارسی‌کد پشتیبانی نمی‌شود.")
        doc = cls(payload.get("name", "قطعه"))
        doc.features = [_feature_from_dict(f) for f in payload.get("features", [])]
        doc.file_path = str(source)
        return doc

def box_mesh(x: float, y: float, z: float):
    a, b, c = x/2, y/2, z/2
    vertices = [(-a,-b,-c),(a,-b,-c),(a,b,-c),(-a,b,-c),
                (-a,-b,c),(a,-b,c),(a,b,c),(-a,b,c)]
    faces = [(0,1,2,3),(4,7,6,5),(0,4,5,1),(1,5,6,2),
             (2,6,7,3),(3,7,4,0)]
    return vertices, faces

def extrude_mesh(profile: list[tuple[float, float]], depth: float, plane: str = "XY"):
    """Create a closed polygonal prism mesh growing from Z=0 to Z=depth."""
    if len(profile) < 3 or depth <= 0:
        raise ValueError("پروفایل یا طول اکسترود معتبر نیست.")
    n = len(profile)
    if plane not in ("XY", "XZ", "YZ"):
        raise ValueError("صفحه اکسترود معتبر نیست.")
    point = {"XY": lambda x,y,d: (x,y,d), "XZ": lambda x,y,d: (x,d,y), "YZ": lambda x,y,d: (d,x,y)}[plane]
    sign_depth = -depth if plane == "XZ" else depth
    vertices = [point(x,y,0.0) for x,y in profile] + [point(x,y,sign_depth) for x,y in profile]
    faces = [tuple(reversed(range(n))), tuple(range(n,2*n))]
    faces.extend((i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n))
    return vertices, faces
