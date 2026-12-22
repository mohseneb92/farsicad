from __future__ import annotations
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF, QBrush
from PySide6.QtWidgets import QWidget
from .model import Document
from .kernel import create_kernel

class Viewport(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent); self.document: Document | None = None; self.kernel = create_kernel(); self.setMinimumSize(420,320)
    def set_document(self, document: Document):
        self.document=document
        if hasattr(self.kernel, "clear_cache"):
            self.kernel.clear_cache()
        self.update()
    def _project(self,p,scale,cx,cy):
        x,y,z=p
        return QPointF(cx+(x-y)*0.866*scale,cy+(x+y)*0.5*scale-z*scale)
    def paintEvent(self,event):
        painter=QPainter(self); painter.setRenderHint(QPainter.RenderHint.Antialiasing,True)
        painter.fillRect(self.rect(),QColor("#202a36")); w,h=self.width(),self.height(); cx,cy=w*.5,h*.56
        painter.setPen(QPen(QColor("#344252"),1))
        for xx in range(0,w,28): painter.drawLine(xx,0,xx,h)
        for yy in range(0,h,28): painter.drawLine(0,yy,w,yy)
        visible=[f for f in (self.document.features if self.document else []) if f.visible and f.kind in ("box","extrude")]
        if not visible:
            painter.setPen(QColor("#aab7c5"))
            msg="اسکچ مستطیلی رسم کنید و سپس Pad را اجرا کنید." if self.document and self.document.features else "برای شروع، از تب مدل‌سازی یک حجم یا اسکچ بسازید."
            painter.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,msg); painter.end(); return
        max_dim=max(max(f.parameters.values()) for f in visible)
        scale=min(w,h)*.50/max(max_dim*2.8,1); offset=0
        palette=["#526b83","#38536d","#45627c","#5d7890","#344b62","#6b8498"]
        for feature in visible:
            if feature.kind=="box": verts,faces=self.kernel.create_box(**feature.parameters)
            else: verts,faces=self.kernel.extrude_profile(feature.profile,feature.parameters["z"])
            verts=[(x+offset,y,z) for x,y,z in verts]; offset+=feature.parameters["x"]*1.45
            projected=[self._project(v,scale,cx,cy) for v in verts]; draw=[]
            for i,face in enumerate(faces):
                pts=[projected[j] for j in face]; draw.append((sum(p.y() for p in pts)/len(pts),pts,palette[i%len(palette)]))
            for _,pts,color in sorted(draw,key=lambda item:item[0]):
                painter.setPen(QPen(QColor("#b8c7d5"),1.15)); painter.setBrush(QBrush(QColor(color))); painter.drawPolygon(QPolygonF(pts))
        painter.end()
