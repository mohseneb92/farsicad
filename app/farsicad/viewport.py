from __future__ import annotations

import math

from PySide6.QtCore import Qt, QPointF, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF, QBrush
from PySide6.QtWidgets import QWidget

from .model import Document
from .kernel import create_kernel
from .viewport_picking import (pick_edge_hit, pick_face_hit,
                               qualify_topology_reference, resolve_topology_target)


class Viewport(QWidget):
    """Lightweight OCCT viewport with revision-local face/edge picking."""
    selectionChanged = Signal(str, int)
    sketchSelected = Signal(str)
    sketchMoved = Signal(str, float, float)
    sketchCoordinates = Signal(float, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.document: Document | None = None
        self.kernel = create_kernel()
        self._solid_meshes: list[tuple[list, list]] = []
        self._solid_shapes = []
        self._geometry_error: str | None = None
        self.selection_mode = "edge"
        self.selected_sketch_id: str | None = None
        self._sketch_drag = None
        self.grid_visible = True
        self.snap_enabled = False
        self.grid_spacing_mm = 10.0
        self.selected_edges: list[str] = []
        self.selected_faces: list[str] = []
        self._topology_items = {"edge": [], "face": []}
        self._view_center = (0.0, 0.0, 0.0)
        self._view_scale = 1.0
        self._view_origin = (0.0, 0.0)
        self.setMinimumSize(420, 320)
        self.setMouseTracking(True)
        # The viewport owns Escape while a sketch drag is active.
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    @property
    def selected_edge_target(self):
        return resolve_topology_target(
            self.selected_edges, self._topology_items["edge"], "لبه"
        )

    @property
    def selected_face_target(self):
        return resolve_topology_target(
            self.selected_faces, self._topology_items["face"], "سطح"
        )

    @property
    def selected_edge_references(self):
        target = self.selected_edge_target
        return target["references"] if target else []

    @property
    def selected_face_references(self):
        target = self.selected_face_target
        return target["references"] if target else []

    def set_selection_mode(self, mode: str):
        if mode not in ("edge", "face"):
            raise ValueError("حالت انتخاب باید edge یا face باشد.")
        self.selection_mode = mode
        self.update()

    def clear_selection(self):
        self.selected_edges.clear()
        self.selected_faces.clear()
        self.selectionChanged.emit(self.selection_mode, 0)
        self.update()

    def set_document(self, document: Document):
        self.document = document
        self.selected_sketch_id = None
        self._solid_meshes = []
        self._solid_shapes = []
        self._topology_items = {"edge": [], "face": []}
        self.selected_edges.clear()
        self.selected_faces.clear()
        self._geometry_error = None
        if hasattr(self.kernel, "clear_cache"):
            self.kernel.clear_cache()
        if getattr(self.kernel.capabilities, "exact_brep", False):
            try:
                shapes = self.kernel.rebuild_document(document)
                self._solid_shapes = list(shapes)
                self._solid_meshes = [self.kernel.tessellate(shape) for shape in shapes]
                body_sources = getattr(self.kernel, "last_rebuild_body_sources", [])
                for body_index, shape in enumerate(shapes):
                    source = (body_sources[body_index] if body_index < len(body_sources)
                              else {"feature_id": None, "body_index": 0})
                    for kind in ("edge", "face"):
                        for item in self.kernel.topology_catalog(shape, kind):
                            source_reference = item["reference"]
                            self._topology_items[kind].append({
                                **item,
                                "body_index": body_index,
                                "source_reference": source_reference,
                                "target_feature_id": source["feature_id"],
                                "target_body_index": source["body_index"],
                                "reference": qualify_topology_reference(body_index, source_reference),
                            })
            except Exception as error:
                self._geometry_error = str(error)
        self.update()

    def _project(self, point, scale, cx, cy, center):
        x, y, z = point
        ox, oy, oz = center
        x, y, z = x - ox, y - oy, z - oz
        return QPointF(cx + (x-y)*0.8660254037844386*scale, cy + (x+y)*0.5*scale-z*scale)

    def _update_view_transform(self, points):
        if not points:
            return
        mins = [min(p[i] for p in points) for i in range(3)]
        maxs = [max(p[i] for p in points) for i in range(3)]
        self._view_center = tuple((mins[i] + maxs[i]) / 2 for i in range(3))
        extent = max(maxs[i] - mins[i] for i in range(3))
        self._view_scale = min(self.width(), self.height()) * 0.58 / max(extent * 1.65, 1.0)
        self._view_origin = (self.width() * 0.5, self.height() * 0.54)

    def _screen_point(self, point):
        return self._project(point, self._view_scale, *self._view_origin, self._view_center)

    @staticmethod
    def _distance(a, b):
        return ((a.x() - b.x()) ** 2 + (a.y() - b.y()) ** 2) ** 0.5

    @staticmethod
    def _camera_depth(point):
        # The isometric projection has a viewing direction parallel to (1, 1, 1).
        x, y, z = point
        return x + y + z

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(event)
        # Sketch entities are selectable independently of solid topology.
        # Pick the closest projected sketch segment within a forgiving pixel tolerance.
        sketch_features = [feature for feature in
                           (self.document.features if self.document else [])
                           if feature.visible and feature.kind in (
                               "sketch_line", "sketch_polyline", "sketch_spline", "sketch_arc",
                               "sketch_polygon", "sketch_ellipse", "sketch_rectangle", "sketch_circle")]
        cursor = (float(event.position().x()), float(event.position().y()))
        sketch_hits = []
        for feature in sketch_features:
            if feature.kind == "sketch_line":
                world = self._sketch_line_world_points(feature)
            elif feature.kind in ("sketch_rectangle", "sketch_circle"):
                world = self._sketch_polyline_world_points(feature)
            else:
                world = self._sketch_polyline_world_points(feature)
            if len(world) < 2:
                continue
            projected = [self._screen_point(point) for point in world]
            pairs = list(zip(projected, projected[1:]))
            if feature.kind in ("sketch_polygon", "sketch_ellipse", "sketch_rectangle", "sketch_circle"):
                pairs.append((projected[-1], projected[0]))
            for start, end in pairs:
                dx, dy = end.x() - start.x(), end.y() - start.y()
                length2 = dx * dx + dy * dy
                t = 0.0 if length2 <= 1e-12 else max(
                    0.0, min(1.0, ((cursor[0] - start.x()) * dx +
                                    (cursor[1] - start.y()) * dy) / length2))
                distance = ((cursor[0] - start.x() - t * dx) ** 2 +
                            (cursor[1] - start.y() - t * dy) ** 2) ** 0.5
                if distance <= 9.0:
                    sketch_hits.append((distance, feature.id))
        if sketch_hits:
            feature_id = min(sketch_hits)[1]
            self.sketchSelected.emit(feature_id)
            feature = next(item for item in sketch_features if item.id == feature_id)
            self._sketch_drag = {
                "id": feature_id,
                "plane": feature.parameters.get("plane", "XY"),
                "scale": max(float(self._view_scale), 1e-9),
                "start": QPointF(event.position()),
                "current": QPointF(event.position()),
            }
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.update()
            return
        if not self._solid_shapes:
            return
        kind = self.selection_mode
        items = self._topology_items.get(kind, [])
        if not items:
            return
        cursor = (float(event.position().x()), float(event.position().y()))
        if kind == "edge":
            candidates = []
            for item in items:
                projected = []
                for point in item.get("points", []):
                    screen = self._screen_point(point)
                    projected.append((screen.x(), screen.y(), self._camera_depth(point)))
                if len(projected) >= 2:
                    candidates.append((item["reference"], projected))
            # Use the actual triangulated B-Rep faces as depth occluders so a
            # rear edge cannot be selected through a nearer visible surface.
            occluders = []
            for item in self._topology_items.get("face", []):
                points = item.get("points", [])
                projected = [self._screen_point(point) for point in points]
                depth_points = [(p.x(), p.y(), self._camera_depth(world))
                                for p, world in zip(projected, points)]
                triangles = [tuple(depth_points[index] for index in triangle)
                             for triangle in item.get("triangles", [])]
                if triangles:
                    occluders.append((item["reference"], triangles))
            reference = pick_edge_hit(candidates, cursor, tolerance=8.0,
                                      occluders=occluders)
        else:
            candidates = []
            for item in items:
                points = item.get("points", [])
                triangles = item.get("triangles", [])
                projected = [self._screen_point(point) for point in points]
                depth_points = [(p.x(), p.y(), self._camera_depth(world))
                                for p, world in zip(projected, points)]
                face_triangles = [tuple(depth_points[index] for index in triangle)
                                  for triangle in triangles]
                if face_triangles:
                    candidates.append((item["reference"], face_triangles))
            reference = pick_face_hit(candidates, cursor)
        if reference is None:
            return
        selected = self.selected_edges if kind == "edge" else self.selected_faces
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if reference in selected:
                selected.remove(reference)
            else:
                selected.append(reference)
        else:
            selected[:] = [reference]
        self.selectionChanged.emit(kind, len(selected))
        self.update()

    def mouseMoveEvent(self, event):
        self._emit_sketch_coordinates(event.position())
        if self._sketch_drag and event.buttons() & Qt.MouseButton.LeftButton:
            self._sketch_drag["current"] = QPointF(event.position())
            self.update()
            return
        return super().mouseMoveEvent(event)

    @staticmethod
    def _screen_delta_to_sketch_delta(sx: float, sy: float, scale: float, plane: str):
        """Invert the isometric screen projection for a principal sketch plane."""
        scale = max(float(scale), 1e-9)
        if plane == "XY":
            a = sx / (0.8660254037844386 * scale)
            b = sy / (0.5 * scale)
            return (a + b) * 0.5, (b - a) * 0.5
        if plane == "XZ":
            dx = sx / (0.8660254037844386 * scale)
            return dx, 0.5 * dx - sy / scale
        if plane == "YZ":
            dx = -sx / (0.8660254037844386 * scale)
            return dx, 0.5 * dx - sy / scale
        raise ValueError("صفحه اسکچ برای جابه‌جایی معتبر نیست.")

    @staticmethod
    def _snap_sketch_delta(dx: float, dy: float, spacing: float):
        spacing = float(spacing)
        if not math.isfinite(spacing) or spacing <= 0:
            raise ValueError("فاصله شبکه باید عددی مثبت و محدود باشد.")
        return round(float(dx) / spacing) * spacing, round(float(dy) / spacing) * spacing

    def _emit_sketch_coordinates(self, position):
        plane, elevation = "XY", 0.0
        if self.document and self.selected_sketch_id:
            try:
                feature = self.document.get_feature(self.selected_sketch_id)
                plane = feature.parameters.get("plane", "XY")
                elevation = float(feature.parameters.get("elevation", 0.0))
            except (KeyError, TypeError, ValueError):
                pass
        origin = self._screen_point({"XY": (0.0, 0.0, elevation),
                                     "XZ": (0.0, elevation, 0.0),
                                     "YZ": (elevation, 0.0, 0.0)}.get(plane, (0.0, 0.0, elevation)))
        dx, dy = self._screen_delta_to_sketch_delta(
            float(position.x() - origin.x()), float(position.y() - origin.y()),
            self._view_scale, plane)
        self.sketchCoordinates.emit(dx, dy)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._sketch_drag:
            drag = self._sketch_drag
            self._sketch_drag = None
            self.unsetCursor()
            delta = event.position() - drag["start"]
            sx, sy = float(delta.x()), float(delta.y())
            # A click selects the sketch; only a deliberate pointer movement drags it.
            if (sx * sx + sy * sy) ** 0.5 < 3.0:
                self.update()
                return
            dx, dy = self._screen_delta_to_sketch_delta(
                sx, sy, drag["scale"], drag["plane"])
            if self.snap_enabled:
                dx, dy = self._snap_sketch_delta(dx, dy, self.grid_spacing_mm)
            if abs(dx) + abs(dy) > 1e-6:
                self.sketchMoved.emit(drag["id"], dx, dy)
            self.update()
            return
        return super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        # Escape cancels an in-progress sketch drag without changing the model.
        if event.key() == Qt.Key.Key_Escape and self._sketch_drag:
            self._sketch_drag = None
            self.unsetCursor()
            self.update()
            event.accept()
            return
        return super().keyPressEvent(event)

    def set_grid_visible(self, visible: bool):
        self.grid_visible = bool(visible)
        self.update()

    def set_snap_enabled(self, enabled: bool):
        self.snap_enabled = bool(enabled)

    def set_grid_spacing(self, spacing_mm: float):
        spacing = float(spacing_mm)
        if not math.isfinite(spacing) or not 0.1 <= spacing <= 10000.0:
            raise ValueError("فاصله شبکه باید بین ۰٫۱ تا ۱۰۰۰۰ میلی‌متر باشد.")
        self.grid_spacing_mm = spacing
        self.update()

    def _draw_grid(self, painter):
        if not self.grid_visible:
            return
        painter.setPen(QPen(QColor("#344252"), 1))
        step = max(8, min(160, int(self.grid_spacing_mm * max(self._view_scale, 0.01))))
        for x in range(0, self.width(), step):
            painter.drawLine(x, 0, x, self.height())
        for y in range(0, self.height(), step):
            painter.drawLine(0, y, self.width(), y)

    def _draw_exact_solids(self, painter):
        points = [p for vertices, _ in self._solid_meshes for p in vertices]
        if not points:
            return False
        self._update_view_transform(points)
        palette = ["#58738d", "#405c76", "#6b8499", "#344d66", "#7890a3"]
        draw_faces = []
        for solid_index, (vertices, faces) in enumerate(self._solid_meshes):
            projected = [self._screen_point(p) for p in vertices]
            for face_index, face in enumerate(faces):
                polygon = [projected[index] for index in face]
                depth = sum(point.y() for point in polygon) / len(polygon)
                color = palette[(solid_index + face_index) % len(palette)]
                draw_faces.append((depth, polygon, color))
        for _, polygon, color in sorted(draw_faces, key=lambda item: item[0]):
            painter.setPen(QPen(QColor("#c1cfdb"), 0.8))
            painter.setBrush(QBrush(QColor(color)))
            painter.drawPolygon(QPolygonF(polygon))
        self._draw_selection_markers(painter)
        return True

    def _draw_selection_markers(self, painter):
        selected = set(self.selected_edges if self.selection_mode == "edge"
                       else self.selected_faces)
        if not selected:
            return
        kind = self.selection_mode
        painter.setPen(QPen(QColor("#ff9b45"), 3))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for item in self._topology_items[kind]:
            if item["reference"] not in selected:
                continue
            points = [self._screen_point(point) for point in item.get("points", [])]
            if kind == "edge" and len(points) >= 2:
                painter.drawPolyline(QPolygonF(points))
            elif kind == "face":
                painter.setBrush(QBrush(QColor(255, 155, 69, 75)))
                for triangle in item.get("triangles", []):
                    if all(0 <= index < len(points) for index in triangle):
                        painter.drawPolygon(QPolygonF([points[index] for index in triangle]))
                painter.setBrush(Qt.BrushStyle.NoBrush)

    def _draw_preview(self, painter):
        visible = [f for f in (self.document.features if self.document else [])
                   if f.visible and f.kind in ("box", "extrude")]
        if not visible:
            return False
        max_dim = max(max(f.parameters.values()) for f in visible)
        scale = min(self.width(), self.height()) * 0.50 / max(max_dim * 2.8, 1)
        cx, cy = self.width() * 0.5, self.height() * 0.56
        offset = 0
        palette = ["#526b83", "#38536d", "#45627c", "#5d7890", "#344b62", "#6b8498"]
        for feature in visible:
            if feature.kind == "box":
                vertices, faces = self.kernel.create_box(**feature.parameters)
            else:
                vertices, faces = self.kernel.extrude_profile(feature.profile, feature.parameters["z"])
            vertices = [(x + offset, y, z) for x, y, z in vertices]
            offset += feature.parameters["x"] * 1.45
            projected = [self._project(point, scale, cx, cy, (0, 0, 0)) for point in vertices]
            draw = []
            for index, face in enumerate(faces):
                polygon = [projected[j] for j in face]
                draw.append((sum(p.y() for p in polygon) / len(polygon), polygon, palette[index % len(palette)]))
            for _, polygon, color in sorted(draw, key=lambda item: item[0]):
                painter.setPen(QPen(QColor("#b8c7d5"), 1.15))
                painter.setBrush(QBrush(QColor(color)))
                painter.drawPolygon(QPolygonF(polygon))
        return True

    @staticmethod
    def _sketch_line_world_points(feature):
        p = feature.parameters
        start_x, start_y = float(p["start_x"]), float(p["start_y"])
        end_x, end_y = float(p["end_x"]), float(p["end_y"])
        elevation = float(p.get("elevation", 0.0))
        plane = p.get("plane", "XY")
        point = {
            "XY": lambda x, y: (x, y, elevation),
            "XZ": lambda x, y: (x, elevation, y),
            "YZ": lambda x, y: (elevation, x, y),
        }.get(plane)
        return [point(start_x, start_y), point(end_x, end_y)] if point else []

    @staticmethod
    def _sketch_polyline_world_points(feature):
        parameters = feature.parameters
        elevation = float(parameters.get("elevation", 0.0))
        plane = parameters.get("plane", "XY")
        mapper = {
            "XY": lambda x, y: (x, y, elevation),
            "XZ": lambda x, y: (x, elevation, y),
            "YZ": lambda x, y: (elevation, x, y),
        }.get(plane)
        if not mapper:
            return []
        if feature.kind == "sketch_rectangle":
            cx, cy = float(parameters.get("center_x", 0.0)), float(parameters.get("center_y", 0.0))
            width, height = float(parameters["x"]), float(parameters["y"])
            coordinates = (feature.profile or
                           [(cx-width/2,cy-height/2),(cx+width/2,cy-height/2),
                            (cx+width/2,cy+height/2),(cx-width/2,cy+height/2)])
        elif feature.kind == "sketch_circle":
            cx, cy, radius = (float(parameters.get("center_x", 0.0)),
                              float(parameters.get("center_y", 0.0)), float(parameters["x"]))
            coordinates = [(cx+radius*__import__("math").cos(i*__import__("math").tau/64),
                            cy+radius*__import__("math").sin(i*__import__("math").tau/64))
                           for i in range(64)]
        elif feature.kind == "sketch_ellipse":
            coordinates = feature.profile or []
        else:
            coordinates = (feature.profile or []) if feature.kind in ("sketch_arc", "sketch_polygon", "sketch_spline") else parameters.get("points", [])
        return [mapper(float(point[0]), float(point[1])) for point in coordinates]

    def _draw_sketch_lines(self, painter):
        features = [feature for feature in
                    (self.document.features if self.document else [])
                    if feature.visible and feature.kind in ("sketch_line", "sketch_polyline", "sketch_spline", "sketch_arc", "sketch_polygon", "sketch_ellipse", "sketch_rectangle", "sketch_circle")]
        if not features:
            return False
        paths = []
        for feature in features:
            if feature.kind == "sketch_line":
                points = self._sketch_line_world_points(feature)
            else:
                points = self._sketch_polyline_world_points(feature)
            paths.append((feature.kind, points))
        points = [point for _, path in paths for point in path]
        if not self._solid_meshes and points:
            self._update_view_transform(points)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        selected_id = getattr(self, "selected_sketch_id", None)
        for feature, (_, path) in zip(features, paths):
            color = "#ffd166" if feature.id == selected_id else "#f29a52"
            width = 3.4 if feature.id == selected_id else 2.2
            painter.setPen(QPen(QColor(color), width))
            screen_path = [self._screen_point(point) for point in path]
            drag = self._sketch_drag
            if drag and drag["id"] == feature.id:
                offset = drag["current"] - drag["start"]
                screen_path = [QPointF(point.x() + offset.x(),
                                       point.y() + offset.y())
                               for point in screen_path]
                painter.setPen(QPen(QColor("#7fd1c8"), width, Qt.PenStyle.DashLine))
            segments = (zip(screen_path, screen_path[1:] + screen_path[:1])
                        if feature.kind in ("sketch_polygon", "sketch_ellipse", "sketch_rectangle", "sketch_circle")
                        else zip(screen_path, screen_path[1:]))
            for start, end in segments:
                painter.drawLine(start, end)
        return bool(points)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor("#202a36"))
        self._draw_grid(painter)
        drawn = self._draw_exact_solids(painter) if self._solid_meshes else False
        if not drawn:
            drawn = self._draw_preview(painter)
        sketch_drawn = self._draw_sketch_lines(painter)
        drawn = drawn or sketch_drawn
        if not drawn:
            painter.setPen(QColor("#aab7c5"))
            if self._geometry_error:
                message = "خطا در بازسازی هندسه؛ تاریخچه یا ابعاد را بررسی کنید."
            elif self.document and self.document.features:
                message = "اسکچ مستطیلی یا دایره‌ای را انتخاب و عملیات سه‌بعدی را اجرا کنید."
            else:
                message = "برای شروع، از تب مدل‌سازی یک حجم یا اسکچ بسازید."
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, message)
        painter.end()
