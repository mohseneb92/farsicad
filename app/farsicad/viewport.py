from __future__ import annotations

from PySide6.QtCore import Qt, QPointF, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF, QBrush
from PySide6.QtWidgets import QWidget

from .model import Document
from .kernel import create_kernel


class Viewport(QWidget):
    """Lightweight OCCT viewport with revision-local face/edge picking."""
    selectionChanged = Signal(str, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.document: Document | None = None
        self.kernel = create_kernel()
        self._solid_meshes: list[tuple[list, list]] = []
        self._solid_shapes = []
        self._geometry_error: str | None = None
        self.selection_mode = "edge"
        self.selected_edges: list[str] = []
        self.selected_faces: list[str] = []
        self._topology_items = {"edge": [], "face": []}
        self._view_center = (0.0, 0.0, 0.0)
        self._view_scale = 1.0
        self._view_origin = (0.0, 0.0)
        self.setMinimumSize(420, 320)
        self.setMouseTracking(True)

    @property
    def selected_edge_references(self):
        return list(self.selected_edges)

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
                if shapes:
                    shape = shapes[-1]
                    self._topology_items = {
                        "edge": self.kernel.topology_catalog(shape, "edge"),
                        "face": self.kernel.topology_catalog(shape, "face"),
                    }
            except Exception as error:
                self._geometry_error = str(error)
        self.update()

    def _project(self, point, scale, cx, cy, center):
        x, y, z = point
        ox, oy, oz = center
        x, y, z = x - ox, y - oy, z - oz
        return QPointF(cx + (x-y)*0.866*scale, cy + (x+y)*0.5*scale-z*scale)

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

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or not self._solid_shapes:
            return super().mousePressEvent(event)
        kind = self.selection_mode
        items = self._topology_items.get(kind, [])
        if not items:
            return
        cursor = QPointF(event.position().x(), event.position().y())
        nearest = min(items, key=lambda item: self._distance(
            cursor, self._screen_point(item["center"])))
        hit_distance = self._distance(cursor, self._screen_point(nearest["center"]))
        # Current picker targets the topological center of mass. It is
        # deterministic and works well for straight edges and face centers.
        if hit_distance > 20.0:
            return
        selected = self.selected_edges if kind == "edge" else self.selected_faces
        reference = nearest["reference"]
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if reference in selected:
                selected.remove(reference)
            else:
                selected.append(reference)
        else:
            selected[:] = [reference]
        self.selectionChanged.emit(kind, len(selected))
        self.update()

    def _draw_grid(self, painter):
        painter.setPen(QPen(QColor("#344252"), 1))
        for x in range(0, self.width(), 28):
            painter.drawLine(x, 0, x, self.height())
        for y in range(0, self.height(), 28):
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
        painter.setPen(QPen(QColor("#ff9b45"), 2))
        painter.setBrush(QBrush(QColor("#ff9b45")))
        for item in self._topology_items[kind]:
            if item["reference"] in selected:
                point = self._screen_point(item["center"])
                painter.drawEllipse(point, 6, 6)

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

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor("#202a36"))
        self._draw_grid(painter)
        drawn = self._draw_exact_solids(painter) if self._solid_meshes else False
        if not drawn:
            drawn = self._draw_preview(painter)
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
