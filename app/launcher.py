from __future__ import annotations

import sys
from pathlib import Path


def _run_kernel_smoke_test() -> int:
    """Exercise the frozen OCP extension and exact geometry path."""
    report = Path.cwd() / "FarsiCAD-kernel-smoke-test.txt"
    try:
        from farsicad.kernel import OpenCascadeKernel

        kernel = OpenCascadeKernel()
        kernel.create_box(10.0, 20.0, 30.0)
        profile = [(-2.0, -3.0), (2.0, -3.0), (2.0, 3.0), (-2.0, 3.0)]
        kernel.extrude_profile(profile, 8.0)
        if len(kernel.shapes) != 2:
            raise RuntimeError("Expected two exact OCCT shapes.")
        for shape in kernel.shapes:
            if shape.IsNull() or not kernel._Analyzer(shape).IsValid():
                raise RuntimeError("Frozen OCCT produced an invalid B-Rep shape.")
            vertices, triangles = kernel.tessellate(shape, 0.5)
            if len(vertices) < 8 or len(triangles) < 12:
                raise RuntimeError("Frozen OCCT tessellation is incomplete.")
        report.write_text("OK", encoding="utf-8")
        return 0
    except Exception as exc:
        report.write_text(f"{type(exc).__name__}: {exc}", encoding="utf-8")
        return 1


if __name__ == "__main__":
    if "--kernel-smoke-test" in sys.argv:
        raise SystemExit(_run_kernel_smoke_test())

    from farsicad.main import main
    raise SystemExit(main())
