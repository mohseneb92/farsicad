# Third-party notices

## Open CASCADE Technology (OCCT)

FarsiCAD uses the Open CASCADE Technology geometry kernel through the OCP Python bindings distributed as `cadquery-ocp`.

- OCP Python bindings: Apache License 2.0.
- OCCT native libraries and headers: GNU LGPL version 2.1 with the Open CASCADE exception.
- The exact license texts and exception must accompany redistributed builds. The application must clearly acknowledge use of OCCT and preserve the rights and notices required by the applicable LGPL terms.
- Before publishing or distributing an installer, verify the exact notices and relinking/replacement requirements against the license files shipped with the pinned OCP wheel. This file is a project checklist, not legal advice.

Upstream references:
- https://github.com/CadQuery/OCP
- https://github.com/Open-Cascade-SAS/OCCT
- https://occt3d.com/dev/doc/overview/html/index.html

## PySide6 / Qt

PySide6 is currently pinned as a runtime dependency. Before redistributing the Windows package, include the applicable Qt/PySide6 notices and verify the selected licensing terms for the distribution model.

## Build policy

The Windows artifact must bundle native OCP modules and their dependent DLLs. Do not publish a release until the CI artifact has been inspected and the application has been tested on a clean Windows 10 machine without FreeCAD installed.
