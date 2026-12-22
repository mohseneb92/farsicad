"""Lightweight native parametric document model (no FreeCAD runtime required)."""
from __future__ import annotations
import json
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

@dataclass
class Feature:
    id: str
    kind: str
    name: str
    parameters: dict[str, float]
    visible: bool = True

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
        if len(self._undo) > 100: self._undo.pop(0)
        self._redo.clear()
    def add_box(self, x: float, y: float, z: float) -> Feature:
        if min(x, y, z) <= 0: raise ValueError("ابعاد باید بزرگ‌تر از صفر باشند.")
        self._checkpoint()
        f = Feature(f"feature-{uuid.uuid4().hex[:12]}", "box", f"مکعب مستطیل {len(self.features)+1}", {"x": float(x), "y": float(y), "z": float(z)})
        self.features.append(f)
        return f
    def update_feature(self, feature_id: str, parameters: dict[str, float]) -> None:
        feature = self.get_feature(feature_id)
        if any(float(v) <= 0 for v in parameters.values()): raise ValueError("مقادیر باید بزرگ‌تر از صفر باشند.")
        self._checkpoint()
        feature.parameters = {k: float(v) for k, v in parameters.items()}
    def get_feature(self, feature_id: str) -> Feature:
        for feature in self.features:
            if feature.id == feature_id: return feature
        raise KeyError(feature_id)
    def undo(self) -> bool:
        if not self._undo: return False
        self._redo.append(self._state()); self._restore(self._undo.pop()); return True
    def redo(self) -> bool:
        if not self._redo: return False
        self._undo.append(self._state()); self._restore(self._redo.pop()); return True
    def _restore(self, state: dict[str, Any]) -> None:
        self.name = state["name"]
        self.features = [Feature(**f) for f in state["features"]]
    def save(self, path: str | Path) -> None:
        target = Path(path)
        payload = {"format": self.FORMAT, "version": self.VERSION, **self._state()}
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        self.file_path = str(target)
    @classmethod
    def load(cls, path: str | Path) -> "Document":
        source = Path(path)
        payload = json.loads(source.read_text(encoding="utf-8"))
        if payload.get("format") != cls.FORMAT or payload.get("version") != cls.VERSION:
            raise ValueError("قالب یا نسخه فایل فارسی‌کد پشتیبانی نمی‌شود.")
        doc = cls(payload.get("name", "قطعه"))
        doc.features = [Feature(**f) for f in payload.get("features", [])]
        doc.file_path = str(source)
        return doc

def box_mesh(x: float, y: float, z: float):
    """Return vertices and polygon faces for a centered rectangular solid."""
    a, b, c = x/2, y/2, z/2
    vertices = [(-a,-b,-c),(a,-b,-c),(a,b,-c),(-a,b,-c),(-a,-b,c),(a,-b,c),(a,b,c),(-a,b,c)]
    faces = [(0,1,2,3),(4,7,6,5),(0,4,5,1),(1,5,6,2),(2,6,7,3),(3,7,4,0)]
    return vertices, faces
