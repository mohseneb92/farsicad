"""Collect only the OCP native runtime and modules used by FarsiCAD."""
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

datas = collect_data_files("OCP")
binaries = collect_dynamic_libs("OCP")
hiddenimports = [
    "OCP.OCP",
    "OCP.BRepBuilderAPI",
    "OCP.BRepAlgoAPI",
    "OCP.BRepMesh",
    "OCP.BRep",
    "OCP.TopExp",
    "OCP.TopAbs",
    "OCP.TopoDS",
    "OCP.TopLoc",
    "OCP.BRepCheck",
    "OCP.BRepFilletAPI",
    "OCP.BRepPrimAPI",
    "OCP.BRepOffsetAPI",
    "OCP.IFSelect",
    "OCP.STEPControl",
    "OCP.gp",
]
