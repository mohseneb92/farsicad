"""Pure screen-space hit testing for the CAD viewport.

All coordinates are projected pixels with a camera-depth value. Larger depth
means closer to the camera. Keeping this module Qt-free makes picking logic
unit-testable on headless CI runners.
"""
from __future__ import annotations

from math import hypot


def point_segment_distance(point, start, end):
    px, py = point
    ax, ay = start[:2]
    bx, by = end[:2]
    dx, dy = bx - ax, by - ay
    length_sq = dx * dx + dy * dy
    if length_sq <= 1.0e-18:
        return hypot(px - ax, py - ay), 0.0
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length_sq))
    qx, qy = ax + t * dx, ay + t * dy
    return hypot(px - qx, py - qy), t


def triangle_hit_depth(point, triangle):
    """Return interpolated depth for a point inside a projected triangle."""
    px, py = point
    (ax, ay, az), (bx, by, bz), (cx, cy, cz) = triangle
    denominator = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
    if abs(denominator) <= 1.0e-12:
        return None
    u = ((by - cy) * (px - cx) + (cx - bx) * (py - cy)) / denominator
    v = ((cy - ay) * (px - cx) + (ax - cx) * (py - cy)) / denominator
    w = 1.0 - u - v
    epsilon = 1.0e-9
    if min(u, v, w) < -epsilon:
        return None
    return u * az + v * bz + w * cz


def _frontmost_surface_depth(occluders, point):
    depths = [
        depth
        for _reference, triangles in occluders
        for triangle in triangles
        if (depth := triangle_hit_depth(point, triangle)) is not None
    ]
    return max(depths) if depths else None


def pick_edge_hit(candidates, cursor, tolerance=8.0, occluders=None,
                  depth_tolerance=1.0e-6):
    """Pick the closest visible edge segment within tolerance.

    Face triangles are optional projected occluders. An edge hit is rejected
    when a face covers its closest screen-space point at a nearer camera depth.
    """
    hits = []
    for reference, points in candidates:
        for start, end in zip(points, points[1:]):
            distance, t = point_segment_distance(cursor, start, end)
            if distance > tolerance:
                continue
            depth = start[2] + (end[2] - start[2]) * t
            qx = start[0] + (end[0] - start[0]) * t
            qy = start[1] + (end[1] - start[1]) * t
            surface_depth = _frontmost_surface_depth(occluders or (), (qx, qy))
            if surface_depth is not None and surface_depth > depth + depth_tolerance:
                continue
            hits.append((distance, -depth, reference))
    if not hits:
        return None
    return min(hits)[2]


def pick_face_hit(candidates, cursor):
    """Pick the frontmost triangulated face covering the cursor."""
    hits = []
    for reference, triangles in candidates:
        for triangle in triangles:
            depth = triangle_hit_depth(cursor, triangle)
            if depth is not None:
                hits.append((-depth, reference))
    if not hits:
        return None
    return min(hits)[1]



def resolve_topology_target(selected_references, topology_items, kind="توپولوژی"):
    """Resolve selected revision-local topology items to one owning feature/body."""
    if not selected_references:
        return None
    lookup = {item["reference"]: item for item in topology_items}
    selected = [lookup.get(reference) for reference in selected_references]
    if any(item is None for item in selected):
        raise ValueError(f"یکی از {kind}های انتخاب‌شده دیگر در هندسه فعلی وجود ندارد.")
    owners = {(item.get("target_feature_id"), item.get("target_body_index"))
              for item in selected}
    if len(owners) != 1:
        raise ValueError(f"برای عملیات روی {kind}، فقط از یک بدنه انتخاب کنید.")
    feature_id, body_index = next(iter(owners))
    if feature_id is None or body_index is None:
        raise ValueError(f"مالک بدنه {kind} انتخاب‌شده مشخص نیست.")
    return {
        "feature_id": feature_id,
        "body_index": body_index,
        "references": [item["source_reference"] for item in selected],
    }

def qualify_topology_reference(body_index, reference):
    """Namespace a revision-local topology reference by its owning body."""
    if isinstance(body_index, bool) or not isinstance(body_index, int) or body_index < 0:
        raise ValueError("شناسه بدنه باید یک عدد صحیح نامنفی باشد.")
    if not isinstance(reference, str) or not reference.strip():
        raise ValueError("شناسه توپولوژی معتبر نیست.")
    return f"body:{body_index}:{reference}"
