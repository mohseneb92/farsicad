"""Exact topology measurement helpers for the FarsiCAD kernel."""
from __future__ import annotations

from math import acos, degrees, isfinite, sqrt
from typing import Any


def _catalog_item(kernel, shape, kind: str, reference: str) -> dict[str, Any]:
    if not isinstance(reference, str) or not reference.strip():
        raise ValueError("شناسه هندسی برای اندازه‌گیری معتبر نیست.")
    catalog = kernel.topology_catalog(shape, kind)
    matches = [item for item in catalog if item.get("reference") == reference]
    if len(matches) != 1:
        raise ValueError(f"شناسه {kind} انتخاب‌شده در هندسه فعلی وجود ندارد؛ انتخاب را تازه‌سازی کنید.")
    return matches[0]


def _finite_positive(value: Any, label: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"مقدار {label} برای اندازه‌گیری معتبر نیست.")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"مقدار {label} برای اندازه‌گیری معتبر نیست.") from exc
    if not isfinite(number) or number <= 0.0:
        raise ValueError(f"مقدار {label} برای اندازه‌گیری معتبر نیست.")
    return number


def measure_edge(kernel, shape, reference: str) -> dict[str, Any]:
    """Measure an exact B-Rep edge; the returned length is in millimetres."""
    item = _catalog_item(kernel, shape, "edge", reference)
    return {"kind": "edge_length", "reference": reference,
            "value": _finite_positive(item.get("measure"), "طول لبه"),
            "unit": "mm"}


def measure_face(kernel, shape, reference: str) -> dict[str, Any]:
    """Measure an exact B-Rep face; the returned area is in square millimetres."""
    item = _catalog_item(kernel, shape, "face", reference)
    return {"kind": "face_area", "reference": reference,
            "value": _finite_positive(item.get("measure"), "مساحت سطح"),
            "unit": "mm^2"}


def measure_center_distance(kernel, shape, first_reference: str,
                            second_reference: str, kind: str = "edge") -> dict[str, Any]:
    """Measure the straight-line distance between two topology-item centres."""
    if kind not in ("edge", "face"):
        raise ValueError("نوع مرجع اندازه‌گیری باید edge یا face باشد.")
    first = _catalog_item(kernel, shape, kind, first_reference)
    second = _catalog_item(kernel, shape, kind, second_reference)
    a, b = first.get("center"), second.get("center")
    if (not isinstance(a, (tuple, list)) or not isinstance(b, (tuple, list))
            or len(a) != 3 or len(b) != 3):
        raise ValueError("مختصات مرکز اجزای انتخاب‌شده معتبر نیست.")
    coordinates = [float(value) for value in (*a, *b)]
    if not all(isfinite(value) for value in coordinates):
        raise ValueError("مختصات مرکز اجزای انتخاب‌شده معتبر نیست.")
    distance = sqrt(sum((float(a[i]) - float(b[i])) ** 2 for i in range(3)))
    return {"kind": "center_distance", "first_reference": first_reference,
            "second_reference": second_reference, "value": distance, "unit": "mm"}


def measure_edge_angle(kernel, shape, first_reference: str,
                       second_reference: str) -> dict[str, Any]:
    """Measure the angle between endpoint chord directions of two B-Rep edges."""
    first = _catalog_item(kernel, shape, "edge", first_reference)
    second = _catalog_item(kernel, shape, "edge", second_reference)

    def direction(item):
        points = item.get("points")
        if not isinstance(points, list) or len(points) < 2:
            raise ValueError("اطلاعات مسیر لبه برای محاسبه زاویه کافی نیست.")
        start, end = points[0], points[-1]
        if len(start) != 3 or len(end) != 3:
            raise ValueError("مختصات لبه برای محاسبه زاویه معتبر نیست.")
        vector = tuple(float(end[i]) - float(start[i]) for i in range(3))
        if not all(isfinite(value) for value in vector):
            raise ValueError("مختصات لبه برای محاسبه زاویه معتبر نیست.")
        length = sqrt(sum(value * value for value in vector))
        if length <= 1.0e-12:
            raise ValueError("جهت لبه برای محاسبه زاویه مشخص نیست.")
        return tuple(value / length for value in vector)

    a, b = direction(first), direction(second)
    cosine = max(-1.0, min(1.0, sum(a[i] * b[i] for i in range(3))))
    return {"kind": "edge_angle", "first_reference": first_reference,
            "second_reference": second_reference,
            "value": degrees(acos(abs(cosine))), "unit": "deg"}
