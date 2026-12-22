from __future__ import annotations
import math
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF, QBrush
from PySide6.QtWidgets import QWidget
from .model import Document, box_mesh

class Viewport(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.document: Document | None = None
        self.setMinimumSize(420, 320)
        self.setBackgroundRole if hasattr(self, "setBackgroundRole") else None
    def set_document(self, document: Document):
        self.document = document
        self.update()
    def _project(self, p, scale, cx, cy):
        x,y,z = p
        # Isometric projection, deliberately software-rendered for older integrated GPUs.
        return QPointF(cx + (x-y)*0.866*scale, cy + (x+y)*0.5*scale - z*scale)
    def paintEvent(self, event):
        painter = QPainter(self); painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor("#202a36"))
        w,h=self.width(),self.height(); cx,cy=w*0.5,h*0.56
        painter.setPen(QPen(QColor("#344252"),1))
        step=28
        for xx in range(0,w,step): painter.drawLine(xx,0,xx,h)
        for yy in range(0,h,step): painter.drawLine(0,yy,w,yy)
        if not self.document or not self.document.features:
            painter.setPen(QColor("#aab7c5")); painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "برای شروع، از تب «مدل‌سازی» یک حجم پایه بسازید")
            painter.end(); return
        # Fit all boxes to the available viewport.
        max_dim=max((max(f.parameters.values()) for f in self.document.features if f.visible), default=10)
        scale=min(w,h)*0.52/max(max_dim*1.8,1)
        offset=0
        for feature in self.document.features:
            if not feature.visible or feature.kind!="box": continue
            verts,faces=box_mesh(**feature.parameters)
            verts=[(x+offset,y,z) for x,y,z in verts]
            offset += feature.parameters["x"]*1.35
            projected=[self._project(v,scale,cx,cy) for v in verts]
            # Draw rear-to-front faces with restrained shading.
            colors=["#526b83","#38536d","#45627c","#5d7890","#344b62","#6b8498"]
            face_data=[]
            for i,face in enumerate(faces):
                pts=[projected[j] for j in face]
                depth=sum(pts[j].y() for j in range(len(pts)))/len(pts)
                face_data.append((depth,pts,colors[i]))
            for _,pts,color in sorted(face_data,key=lambda item:item[0]):
                painter.setPen(QPen(QColor("#b8c7d5"),1.15)); painter.setBrush(QBrush(QColor(color)))
                painter.drawPolygon(QPolygonF(pts))
        painter.end()
