from __future__ import annotations

import sys
import tempfile
from pathlib import Path


def _run_kernel_smoke_test() -> int:
    """Exercise exact OCCT features and STEP export in the frozen executable."""
    report = Path.cwd() / "FarsiCAD-kernel-smoke-test.txt"
    completed: list[str] = []
    try:
        from farsicad.kernel import OpenCascadeKernel
        from farsicad.model import Document

        def verify_document(label: str, document: Document) -> None:
            kernel = OpenCascadeKernel()
            shapes = kernel.rebuild_document(document)
            if len(shapes) != 1:
                raise RuntimeError(f"{label}: expected one final solid, got {len(shapes)}.")
            shape = shapes[0]
            if shape.IsNull() or not kernel._Analyzer(shape).IsValid():
                raise RuntimeError(f"{label}: OCCT returned an invalid B-Rep.")
            vertices, triangles = kernel.tessellate(shape, 0.4)
            if len(vertices) < 8 or len(triangles) < 12:
                raise RuntimeError(f"{label}: tessellation is incomplete.")
            completed.append(label)

        # Direct native-kernel construction and tessellation.
        kernel = OpenCascadeKernel()
        kernel.create_box(10.0, 20.0, 30.0)
        box = kernel.shapes[-1]
        if box.IsNull() or not kernel._Analyzer(box).IsValid():
            raise RuntimeError("Box: invalid exact B-Rep.")
        if len(kernel.tessellate(box, 0.4)[1]) < 12:
            raise RuntimeError("Box: tessellation is incomplete.")
        completed.append("box")

        pad_doc = Document("Frozen Pad")
        pad_sketch = pad_doc.add_sketch_rectangle(40, 30)
        pad_doc.add_extrude(pad_sketch.id, 20)
        verify_document("pad", pad_doc)

        loft_doc = Document("Frozen Loft")
        lower = loft_doc.add_sketch_rectangle(30, 20, elevation=0)
        upper = loft_doc.add_sketch_rectangle(15, 10, elevation=40)
        loft_doc.add_loft([lower.id, upper.id])
        verify_document("loft", loft_doc)

        pocket_doc = Document("Frozen Pocket")
        base = pocket_doc.add_sketch_rectangle(40, 30)
        pocket_doc.add_extrude(base.id, 20)
        cut = pocket_doc.add_sketch_rectangle(8, 6)
        pocket_doc.add_pocket(cut.id, 5)
        verify_document("pocket", pocket_doc)

        hole_doc = Document("Frozen Hole")
        base = hole_doc.add_sketch_rectangle(40, 30)
        hole_doc.add_extrude(base.id, 20)
        circle = hole_doc.add_sketch_circle(3, 8, -6)
        hole_doc.add_hole(circle.id, 12)
        verify_document("hole", hole_doc)

        fillet_doc = Document("Frozen Fillet")
        base = fillet_doc.add_sketch_rectangle(40, 30)
        fillet_doc.add_extrude(base.id, 20)
        fillet_doc.add_fillet(1.5)
        verify_document("fillet", fillet_doc)

        chamfer_doc = Document("Frozen Chamfer")
        base = chamfer_doc.add_sketch_rectangle(40, 30)
        chamfer_doc.add_extrude(base.id, 20)
        chamfer_doc.add_chamfer(1.0)
        verify_document("chamfer", chamfer_doc)

        revolve_doc = Document("Frozen Revolve")
        profile = revolve_doc.add_sketch_rectangle(10, 20, 10, 0)
        revolve_doc.add_revolve(profile.id)
        verify_document("revolve", revolve_doc)

        pattern_doc = Document("Frozen Linear Pattern")
        base = pattern_doc.add_sketch_rectangle(10, 8)
        pattern_doc.add_extrude(base.id, 6)
        pattern_doc.add_linear_pattern(3, 20)
        verify_document("linear_pattern", pattern_doc)

        mirror_doc = Document("Frozen Mirror")
        base = mirror_doc.add_sketch_rectangle(10, 8, 15, 0)
        mirror_doc.add_extrude(base.id, 6)
        mirror_doc.add_mirror()
        verify_document("mirror", mirror_doc)

        circular_pattern_doc = Document("Frozen Circular Pattern")
        base = circular_pattern_doc.add_sketch_rectangle(10, 8, 15, 0)
        circular_pattern_doc.add_extrude(base.id, 6)
        circular_pattern_doc.add_circular_pattern(4, 360, "Z")
        verify_document("circular_pattern", circular_pattern_doc)

        rectangular_pattern_doc = Document("Frozen Rectangular Pattern")
        base = rectangular_pattern_doc.add_sketch_rectangle(10, 8)
        rectangular_pattern_doc.add_extrude(base.id, 6)
        rectangular_pattern_doc.add_rectangular_pattern(3, 2, 20, 20)
        verify_document("rectangular_pattern", rectangular_pattern_doc)

        with tempfile.TemporaryDirectory(prefix="farsicad-smoke-") as folder:
            step_path = Path(folder) / "kernel-smoke.step"
            export_kernel = OpenCascadeKernel()
            exported = export_kernel.export_step(pocket_doc, step_path)
            if not Path(exported).is_file() or Path(exported).stat().st_size < 128:
                raise RuntimeError("STEP export did not create a valid non-empty file.")
            completed.append("step_export")

        report.write_text("OK: " + ", ".join(completed), encoding="utf-8")
        return 0
    except Exception as exc:
        report.write_text(
            f"FAILED after [{', '.join(completed)}]: {type(exc).__name__}: {exc}",
            encoding="utf-8",
        )
        return 1


if __name__ == "__main__":
    if "--kernel-smoke-test" in sys.argv:
        raise SystemExit(_run_kernel_smoke_test())

    from farsicad.main import main
    raise SystemExit(main())
