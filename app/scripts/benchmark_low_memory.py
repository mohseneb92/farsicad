from __future__ import annotations

import argparse
import json
import platform
import time
from pathlib import Path


def working_set_bytes() -> int:
    if platform.system() == "Windows":
        import ctypes
        from ctypes import wintypes

        class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        counters = PROCESS_MEMORY_COUNTERS()
        counters.cb = ctypes.sizeof(counters)

        # Declare the Win32 signatures explicitly. Without argtypes/restype,
        # ctypes defaults to a 32-bit int and can truncate HANDLE values on
        # 64-bit Windows.
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        get_current_process = kernel32.GetCurrentProcess
        get_current_process.argtypes = []
        get_current_process.restype = wintypes.HANDLE
        get_process_memory_info = psapi.GetProcessMemoryInfo
        get_process_memory_info.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(PROCESS_MEMORY_COUNTERS),
            wintypes.DWORD,
        ]
        get_process_memory_info.restype = wintypes.BOOL

        process = get_current_process()
        if not get_process_memory_info(process, ctypes.byref(counters), counters.cb):
            raise ctypes.WinError(ctypes.get_last_error())
        return int(counters.WorkingSetSize)

    import resource
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(peak * (1024 if platform.system() != "Darwin" else 1))


def main() -> int:
    parser = argparse.ArgumentParser(description="Low-memory CAD kernel smoke benchmark")
    parser.add_argument("--output", default="build/FarsiCAD-resource-report.json")
    parser.add_argument("--max-working-set-mib", type=float, default=1024.0)
    args = parser.parse_args()

    from farsicad.kernel import create_kernel
    from farsicad.model import Document

    started = time.perf_counter()
    document = Document("Low-memory benchmark")
    for _ in range(3):
        document.add_box(100.0, 80.0, 60.0)
    kernel = create_kernel()
    if not kernel.capabilities.exact_brep:
        raise RuntimeError("Exact OCCT B-Rep kernel is unavailable")
    shapes = kernel.rebuild_document(document)
    if len(shapes) != 3:
        raise RuntimeError(f"Expected 3 exact solids, got {len(shapes)}")
    tessellated = [kernel.tessellate(shape) for shape in shapes]
    if any(not vertices or not faces for vertices, faces in tessellated):
        raise RuntimeError("A benchmark solid produced an empty display mesh")

    elapsed = time.perf_counter() - started
    memory = working_set_bytes()
    report = {
        "environment": platform.platform(),
        "python": platform.python_version(),
        "benchmark": "3 exact 100x80x60 mm B-Rep boxes plus tessellation",
        "solid_count": len(shapes),
        "elapsed_seconds": round(elapsed, 3),
        "working_set_mib": round(memory / (1024 * 1024), 2),
        "ci_memory_limit_mib": args.max_working_set_mib,
        "note": "GitHub-hosted runner measurement; not a substitute for the user's 4 GB Windows 10 PC test.",
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    if memory > args.max_working_set_mib * 1024 * 1024:
        raise RuntimeError(
            f"Working set {memory / (1024 * 1024):.1f} MiB exceeds "
            f"limit {args.max_working_set_mib:.1f} MiB"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
