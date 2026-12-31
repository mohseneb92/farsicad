import tempfile
import unittest
from pathlib import Path

from farsicad.kernel import OpenCascadeKernel, PreviewMeshKernel, create_kernel
from farsicad.model import Document


class KernelAdapterTests(unittest.TestCase):

    def test_rebuild_diagnostics_locates_first_failing_feature(self):
        kernel = object.__new__(OpenCascadeKernel)
        document = Document("Rebuild diagnosis")
        document.add_box(20, 20, 20)
        sketch = document.add_sketch_rectangle(5, 5)
        pad = document.add_extrude(sketch.id, 10, target_id=document.features[0].id)

        calls = []
        def simulated_rebuild(prefix_document):
            kinds = [feature.kind for feature in prefix_document.features]
            calls.append(tuple(kinds))
            if "extrude" in kinds:
                raise ValueError("simulated OCCT rebuild failure")
            return []

        kernel.rebuild_document = simulated_rebuild
        report = kernel.diagnose_rebuild(document)
        self.assertFalse(report["is_valid"])
        self.assertEqual(report["status"], "rebuild_failed")
        self.assertEqual(report["failed_feature"]["feature_id"], pad.id)
        self.assertEqual(report["failed_feature"]["kind"], "extrude")
        self.assertEqual(report["rebuilt_feature_count"], 2)
        self.assertGreaterEqual(len(calls), 2)

    def test_rebuild_diagnostics_reports_success_and_invalid_history(self):
        kernel = object.__new__(OpenCascadeKernel)
        document = Document("Successful rebuild diagnosis")
        document.add_box(10, 10, 10)
        kernel.rebuild_document = lambda prefix_document: []
        report = kernel.diagnose_rebuild(document)
        self.assertTrue(report["is_valid"])
        self.assertEqual(report["status"], "success")
        self.assertEqual(report["rebuilt_feature_count"], 1)

        document.features[0].id = ""
        invalid = kernel.diagnose_rebuild(document)
        self.assertFalse(invalid["is_valid"])
        self.assertEqual(invalid["status"], "invalid_history")
        self.assertIsNone(invalid["failed_feature"])

    def test_default_backend_uses_occt(self):
        kernel = create_kernel()
        self.assertIsInstance(kernel, OpenCascadeKernel)
        self.assertTrue(kernel.capabilities.exact_brep)

    def test_exact_box_and_extrusion(self):
        kernel = OpenCascadeKernel()
        kernel.create_box(10, 20, 30)
        self.assertEqual(len(kernel.shapes), 1)
        self.assertFalse(kernel.shapes[-1].IsNull())

        profile = [(-2, -3), (2, -3), (2, 3), (-2, 3)]
        kernel.extrude_profile(profile, 8)
        self.assertEqual(len(kernel.shapes), 2)
        self.assertFalse(kernel.shapes[-1].IsNull())


    def test_topology_catalog_enumerates_real_faces_and_edges(self):
        kernel = OpenCascadeKernel()
        shape = kernel._MakeBox(10.0, 20.0, 30.0).Shape()

        edges = kernel.topology_catalog(shape, "edge")
        faces = kernel.topology_catalog(shape, "face")

        self.assertEqual(len(edges), 12)
        self.assertEqual(len(faces), 6)
        self.assertEqual([item["index"] for item in edges], list(range(1, 13)))
        self.assertEqual([item["index"] for item in faces], list(range(1, 7)))
        self.assertEqual(len({item["reference"] for item in edges}), 12)
        self.assertEqual(len({item["reference"] for item in faces}), 6)
        self.assertTrue(all(item["measure"] > 0 for item in edges + faces))
        self.assertTrue(all(len(item["center"]) == 3 for item in edges + faces))

    def test_topology_catalog_rejects_unknown_subshape_kind(self):
        kernel = OpenCascadeKernel()
        shape = kernel._MakeBox(10.0, 10.0, 10.0).Shape()
        with self.assertRaisesRegex(ValueError, "face یا edge"):
            kernel.topology_catalog(shape, "vertex")

    def test_shape_validation_reports_valid_solid_metrics(self):
        kernel = OpenCascadeKernel()
        shape = kernel._MakeBox(10.0, 20.0, 30.0).Shape()
        report = kernel.validate_shape(shape)
        self.assertTrue(report["is_valid"])
        self.assertTrue(report["is_solid"])
        self.assertEqual(report["solid_count"], 1)
        self.assertEqual(report["shell_count"], 1)
        self.assertEqual(report["face_count"], 6)
        self.assertEqual(report["edge_count"], 12)
        self.assertAlmostEqual(report["volume"], 6000.0, places=5)
        self.assertAlmostEqual(report["surface_area"], 2200.0, places=5)
        self.assertEqual(report["center_of_mass"], (5.0, 10.0, 15.0))
        self.assertEqual(report["bounding_box"]["min"], (0.0, 0.0, 0.0))
        self.assertEqual(report["bounding_box"]["max"], (10.0, 20.0, 30.0))
        self.assertEqual(report["bounding_box"]["size"], (10.0, 20.0, 30.0))
        self.assertEqual(report["issues"], [])

    def test_interference_check_detects_partial_overlap_and_exact_volume(self):
        kernel = OpenCascadeKernel()
        first = kernel._MakeBox(10.0, 10.0, 10.0).Shape()
        overlapping = kernel._MakeBox(
            kernel._Point(5.0, 0.0, 0.0),
            kernel._Point(15.0, 10.0, 10.0),
        ).Shape()
        report = kernel.check_interferences([first, overlapping])
        self.assertTrue(report["has_interference"])
        self.assertEqual(report["body_count"], 2)
        self.assertEqual(report["pair_count"], 1)
        self.assertEqual(report["interference_count"], 1)
        self.assertAlmostEqual(report["interferences"][0]["overlap_volume_mm3"], 500.0, places=5)

    def test_interference_check_ignores_disjoint_and_face_touching_bodies(self):
        kernel = OpenCascadeKernel()
        first = kernel._MakeBox(10.0, 10.0, 10.0).Shape()
        touching = kernel._MakeBox(
            kernel._Point(10.0, 0.0, 0.0),
            kernel._Point(20.0, 10.0, 10.0),
        ).Shape()
        distant = kernel._MakeBox(
            kernel._Point(30.0, 0.0, 0.0),
            kernel._Point(40.0, 10.0, 10.0),
        ).Shape()
        report = kernel.check_interferences([first, touching, distant])
        self.assertFalse(report["has_interference"])
        self.assertEqual(report["interference_count"], 0)
        self.assertEqual(report["pair_count"], 3)

    def test_interference_check_rejects_invalid_shapes_and_tolerance(self):
        from OCP.TopoDS import TopoDS_Shape
        kernel = OpenCascadeKernel()
        solid = kernel._MakeBox(1.0, 1.0, 1.0).Shape()
        with self.assertRaisesRegex(ValueError, "بدنه شماره 2"):
            kernel.check_interferences([solid, TopoDS_Shape()])
        for tolerance in (-1.0, float("nan"), float("inf"), True, "bad"):
            with self.subTest(tolerance=tolerance):
                with self.assertRaisesRegex(ValueError, "تلرانس"):
                    kernel.check_interferences([solid], tolerance)

    def test_mass_properties_calculates_volume_area_center_and_mass(self):
        kernel = OpenCascadeKernel()
        shape = kernel._MakeBox(10.0, 20.0, 30.0).Shape()

        geometry = kernel.mass_properties(shape)
        self.assertAlmostEqual(geometry["volume_mm3"], 6000.0, places=5)
        self.assertAlmostEqual(geometry["surface_area_mm2"], 2200.0, places=5)
        self.assertEqual(geometry["center_of_mass_mm"], (5.0, 10.0, 15.0))
        self.assertEqual(geometry["bounding_box_mm"]["size"], (10.0, 20.0, 30.0))
        self.assertNotIn("mass_kg", geometry)

        steel = kernel.mass_properties(shape, density_kg_m3=7850.0)
        self.assertAlmostEqual(steel["mass_kg"], 0.0471, places=9)
        self.assertEqual(steel["density_kg_m3"], 7850.0)

    def test_mass_properties_rejects_invalid_density_and_geometry(self):
        kernel = OpenCascadeKernel()
        shape = kernel._MakeBox(1.0, 1.0, 1.0).Shape()
        for density in (0, -1, float("inf"), float("nan"), True, "steel"):
            with self.subTest(density=density):
                with self.assertRaisesRegex(ValueError, "چگالی"):
                    kernel.mass_properties(shape, density_kg_m3=density)

        from OCP.TopoDS import TopoDS_Shape
        with self.assertRaisesRegex(ValueError, "هندسه نامعتبر"):
            kernel.mass_properties(TopoDS_Shape(), density_kg_m3=7850.0)

    def test_shape_validation_identifies_open_non_solid_geometry(self):
        kernel = OpenCascadeKernel()
        polygon = kernel._MakePolygon()
        for point in ((0, 0, 0), (10, 0, 0), (0, 10, 0)):
            polygon.Add(kernel._Point(*point))
        polygon.Close()
        face = kernel._MakeFace(polygon.Wire()).Face()
        report = kernel.validate_shape(face)
        self.assertFalse(report["is_valid"])
        self.assertFalse(report["is_solid"])
        self.assertEqual(report["solid_count"], 0)
        self.assertTrue(any("Solid" in issue for issue in report["issues"]))

    def test_shape_validation_handles_null_and_collections(self):
        from OCP.TopoDS import TopoDS_Shape
        kernel = OpenCascadeKernel()
        null_report = kernel.validate_shape(TopoDS_Shape())
        self.assertFalse(null_report["is_valid"])
        self.assertIn("تهی", null_report["issues"][0])
        self.assertEqual(null_report["center_of_mass"], (0.0, 0.0, 0.0))
        self.assertEqual(null_report["bounding_box"]["size"], (0.0, 0.0, 0.0))
        solid = kernel._MakeBox(2.0, 3.0, 4.0).Shape()
        collection = kernel.validate_shapes([solid, TopoDS_Shape()])
        self.assertFalse(collection["is_valid"])
        self.assertEqual(collection["shape_count"], 2)
        self.assertEqual(collection["invalid_indices"], [1])

    def test_exact_shape_tessellation_for_viewport(self):
        kernel = OpenCascadeKernel()
        kernel.create_box(10, 20, 30)
        shape = kernel.shapes[-1]
        vertices, triangles = kernel.tessellate(shape, 0.5)
        self.assertGreaterEqual(len(vertices), 8)
        self.assertGreaterEqual(len(triangles), 12)
        self.assertTrue(all(0 <= index < len(vertices)
                            for triangle in triangles for index in triangle))

    def test_exact_revolve_builds_valid_solid_and_tessellates(self):
        doc = Document("Revolve solid test")
        sketch = doc.add_sketch_rectangle(20, 30)
        doc.add_revolve(sketch.id)
        kernel = OpenCascadeKernel()
        shapes = kernel.rebuild_document(doc)
        self.assertEqual(len(shapes), 1)
        self.assertFalse(shapes[0].IsNull())
        self.assertTrue(kernel._Analyzer(shapes[0]).IsValid())
        from OCP.BRepGProp import BRepGProp
        from OCP.GProp import GProp_GProps
        properties = GProp_GProps()
        BRepGProp.SurfaceProperties_s(shapes[0], properties)
        self.assertGreater(properties.Mass(), 0)
        vertices, triangles = kernel.tessellate(shapes[0], 0.8)
        self.assertGreater(len(vertices), 20)
        self.assertGreater(len(triangles), 20)

    def test_exact_revolve_supports_all_principal_sketch_planes(self):
        for plane in ("XY", "XZ", "YZ"):
            with self.subTest(plane=plane):
                doc = Document(f"Revolve on {plane}")
                sketch = doc.add_sketch_rectangle(12, 20, plane=plane)
                doc.add_revolve(sketch.id)
                kernel = OpenCascadeKernel()
                shapes = kernel.rebuild_document(doc)
                self.assertEqual(len(shapes), 1)
                self.assertTrue(kernel._Analyzer(shapes[0]).IsValid())
                vertices, triangles = kernel.tessellate(shapes[0], 0.8)
                self.assertGreater(len(vertices), 20)
                self.assertGreater(len(triangles), 20)
                spans = [max(p[i] for p in vertices) - min(p[i] for p in vertices)
                         for i in range(3)]
                axial_axis = {"XY": 1, "XZ": 2, "YZ": 2}[plane]
                self.assertAlmostEqual(spans[axial_axis], 20.0, delta=0.2)

    def test_step_export_from_parametric_document(self):
        doc = Document("STEP export test")
        sketch = doc.add_sketch_rectangle(40, 20)
        doc.add_extrude(sketch.id, 15)
        kernel = OpenCascadeKernel()
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "part.step"
            result = kernel.export_step(doc, target)
            self.assertEqual(result, str(target))
            self.assertTrue(target.is_file())
            self.assertGreater(target.stat().st_size, 100)
            self.assertIn("ISO-10303-21", target.read_text(errors="ignore"))

    def test_step_import_round_trip_preserves_multiple_solids(self):
        kernel = OpenCascadeKernel()
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "assembly.step"
            writer = kernel._StepWriter()
            first = kernel._MakeBox(10.0, 8.0, 6.0).Shape()
            second = kernel._MakeBox(
                kernel._Point(20.0, 0.0, 0.0),
                kernel._Point(25.0, 4.0, 3.0),
            ).Shape()
            self.assertEqual(writer.Transfer(first, kernel._StepAsIs), kernel._StepDone)
            self.assertEqual(writer.Transfer(second, kernel._StepAsIs), kernel._StepDone)
            self.assertEqual(writer.Write(str(target)), kernel._StepDone)

            imported = OpenCascadeKernel().import_step(target)
            self.assertEqual(len(imported), 2)
            reports = [kernel.validate_shape(shape) for shape in imported]
            self.assertTrue(all(report["is_valid"] for report in reports))
            self.assertAlmostEqual(
                sum(report["volume"] for report in reports),
                10.0 * 8.0 * 6.0 + 5.0 * 4.0 * 3.0,
                delta=1.0e-5,
            )

    def test_iges_export_and_import_round_trip_preserves_valid_solid(self):
        doc = Document("IGES export/import test")
        doc.add_box(10.0, 20.0, 30.0)
        kernel = OpenCascadeKernel()
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "part.iges"
            result = kernel.export_iges(doc, target)
            self.assertEqual(result, str(target))
            self.assertTrue(target.is_file())
            self.assertGreater(target.stat().st_size, 100)
            imported = OpenCascadeKernel().import_iges(target)
            self.assertEqual(len(imported), 1)
            report = OpenCascadeKernel().validate_shape(imported[0])
            self.assertTrue(report["is_valid"])
            self.assertAlmostEqual(report["volume"], 6000.0, delta=1e-5)

    def test_stl_and_obj_exports_write_faceted_geometry(self):
        doc = Document("Mesh export test")
        doc.add_box(10.0, 20.0, 30.0)
        kernel = OpenCascadeKernel()
        with tempfile.TemporaryDirectory() as folder:
            stl = Path(folder) / "part.stl"
            obj = Path(folder) / "part.obj"
            self.assertEqual(kernel.export_stl(doc, stl), str(stl))
            self.assertEqual(kernel.export_obj(doc, obj), str(obj))
            stl_text = stl.read_text(encoding="ascii")
            obj_text = obj.read_text(encoding="ascii")
            self.assertIn("solid ebra_cad", stl_text)
            self.assertIn("facet normal", stl_text)
            self.assertIn("v ", obj_text)
            self.assertIn("f ", obj_text)

    def test_obj_import_reads_faces_and_rejects_invalid_indices(self):
        kernel = OpenCascadeKernel()
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "triangle.obj"
            target.write_text("v 0 0 0\nv 10 0 0\nv 0 10 0\nf 1 2 3\n", encoding="utf-8")
            shapes = kernel.import_obj(target)
            self.assertEqual(len(shapes), 1)
            vertices, triangles = kernel.tessellate(shapes[0], 0.1)
            self.assertEqual(len(triangles), 1)
            self.assertEqual(len(vertices), 3)
            invalid = Path(folder) / "bad.obj"
            invalid.write_text("v 0 0 0\nf 1 2 3\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "خارج از محدوده"):
                kernel.import_obj(invalid)

    def test_embedded_obj_mesh_rebuilds_after_source_is_removed(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "triangle.obj"
            source.write_text("v 0 0 0\nv 10 0 0\nv 0 10 0\nf 1 2 3\n", encoding="utf-8")
            doc = Document("Embedded OBJ mesh")
            doc.add_imported_mesh(source, "obj")
            source.unlink()
            rebuilt = OpenCascadeKernel().rebuild_document(doc)
            self.assertEqual(len(rebuilt), 1)
            self.assertEqual(len(OpenCascadeKernel().tessellate(rebuilt[0])[1]), 1)

    def test_stl_import_reads_ascii_triangle_mesh(self):
        kernel = OpenCascadeKernel()
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "triangle.stl"
            target.write_text(
                "solid triangle\\n"
                " facet normal 0 0 1\\n"
                "  outer loop\\n"
                "   vertex 0 0 0\\n"
                "   vertex 10 0 0\\n"
                "   vertex 0 10 0\\n"
                "  endloop\\n"
                " endfacet\\n"
                "endsolid triangle\\n",
                encoding="ascii",
            )
            shapes = kernel.import_stl(target)
            self.assertEqual(len(shapes), 1)
            vertices, triangles = kernel.tessellate(shapes[0], 0.1)
            self.assertEqual(len(triangles), 1)
            self.assertEqual(len(vertices), 3)

    def test_stl_import_rejects_missing_and_empty_files(self):
        kernel = OpenCascadeKernel()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaisesRegex(ValueError, "وجود ندارد یا خالی"):
                kernel.import_stl(root / "missing.stl")
            empty = root / "empty.stl"
            empty.write_bytes(b"")
            with self.assertRaisesRegex(ValueError, "وجود ندارد یا خالی"):
                kernel.import_stl(empty)

    def test_iges_import_rejects_missing_and_empty_files(self):
        kernel = OpenCascadeKernel()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaisesRegex(ValueError, "وجود ندارد یا خالی"):
                kernel.import_iges(root / "missing.iges")
            empty = root / "empty.iges"
            empty.write_bytes(b"")
            with self.assertRaisesRegex(ValueError, "وجود ندارد یا خالی"):
                kernel.import_iges(empty)

    def test_step_import_rejects_missing_empty_and_invalid_files(self):
        kernel = OpenCascadeKernel()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaisesRegex(ValueError, "وجود ندارد یا خالی"):
                kernel.import_step(root / "missing.step")
            empty = root / "empty.step"
            empty.write_bytes(b"")
            with self.assertRaisesRegex(ValueError, "وجود ندارد یا خالی"):
                kernel.import_step(empty)
            invalid = root / "invalid.step"
            invalid.write_text("not a STEP document", encoding="ascii")
            with self.assertRaisesRegex(ValueError, "STEP"):
                kernel.import_step(invalid)

    def test_document_rebuild_restores_embedded_step_as_multiple_bodies(self):
        kernel = OpenCascadeKernel()
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "two_bodies.step"
            writer = kernel._StepWriter()
            first = kernel._MakeBox(10.0, 8.0, 6.0).Shape()
            second = kernel._MakeBox(
                kernel._Point(20.0, 0.0, 0.0),
                kernel._Point(25.0, 4.0, 3.0),
            ).Shape()
            self.assertEqual(writer.Transfer(first, kernel._StepAsIs), kernel._StepDone)
            self.assertEqual(writer.Transfer(second, kernel._StepAsIs), kernel._StepDone)
            self.assertEqual(writer.Write(str(source)), kernel._StepDone)
            doc = Document("Imported STEP")
            doc.add_imported_step(source)
            source.unlink()
            rebuilt = OpenCascadeKernel().rebuild_document(doc)
            self.assertEqual(len(rebuilt), 2)
            reports = [kernel.validate_shape(shape) for shape in rebuilt]
            self.assertTrue(all(report["is_valid"] for report in reports))
            self.assertAlmostEqual(
                sum(report["volume"] for report in reports),
                10.0 * 8.0 * 6.0 + 5.0 * 4.0 * 3.0,
                delta=1.0e-5,
            )

    def test_boolean_pocket_rebuilds_final_solid(self):
        doc = Document("Pocket boolean test")
        base_sketch = doc.add_sketch_rectangle(40, 30)
        pad = doc.add_extrude(base_sketch.id, 20)
        pocket_sketch = doc.add_sketch_rectangle(10, 8)
        pocket = doc.add_pocket(pocket_sketch.id, 6)
        kernel = OpenCascadeKernel()
        final_shapes = kernel.rebuild_document(doc)
        self.assertEqual(len(final_shapes), 1)
        self.assertFalse(final_shapes[0].IsNull())
        self.assertTrue(kernel._Analyzer(final_shapes[0]).IsValid())


    def test_boolean_hole_rebuilds_valid_solid(self):
        doc = Document("Hole boolean test")
        base_sketch = doc.add_sketch_rectangle(40, 30)
        pad = doc.add_extrude(base_sketch.id, 20)
        circle = doc.add_sketch_circle(4, 8, -5)
        doc.add_hole(circle.id, 12)
        kernel = OpenCascadeKernel()
        final_shapes = kernel.rebuild_document(doc)
        self.assertEqual(len(final_shapes), 1)
        self.assertFalse(final_shapes[0].IsNull())
        self.assertTrue(kernel._Analyzer(final_shapes[0]).IsValid())

    def test_pocket_uses_actual_pad_top_face(self):
        doc = Document("Pad top reference test")
        base_sketch = doc.add_sketch_rectangle(40, 30)
        doc.add_extrude(base_sketch.id, 20)
        pocket_sketch = doc.add_sketch_rectangle(8, 6)
        pocket = doc.add_pocket(pocket_sketch.id, 5)
        self.assertEqual(pocket.parameters["base_top_z"], 20.0)
        kernel = OpenCascadeKernel()
        final_shapes = kernel.rebuild_document(doc)
        self.assertEqual(len(final_shapes), 1)
        self.assertTrue(kernel._Analyzer(final_shapes[0]).IsValid())

    def test_exact_fillet_rebuilds_valid_solid(self):
        doc = Document("Fillet test")
        sketch = doc.add_sketch_rectangle(40, 30)
        doc.add_extrude(sketch.id, 20)
        doc.add_fillet(2.0)
        kernel = OpenCascadeKernel()
        shapes = kernel.rebuild_document(doc)
        self.assertEqual(len(shapes), 1)
        self.assertTrue(kernel._Analyzer(shapes[0]).IsValid())

    def test_exact_chamfer_rebuilds_valid_solid(self):
        doc = Document("Chamfer test")
        sketch = doc.add_sketch_rectangle(40, 30)
        doc.add_extrude(sketch.id, 20)
        doc.add_chamfer(1.0)
        kernel = OpenCascadeKernel()
        shapes = kernel.rebuild_document(doc)
        self.assertEqual(len(shapes), 1)
        self.assertTrue(kernel._Analyzer(shapes[0]).IsValid())

    def test_exact_linear_pattern_builds_valid_solid(self):
        doc = Document("Linear pattern test")
        sketch = doc.add_sketch_rectangle(10, 8)
        doc.add_extrude(sketch.id, 6)
        doc.add_linear_pattern(3, 20)
        kernel = OpenCascadeKernel()
        shapes = kernel.rebuild_document(doc)
        self.assertEqual(len(shapes), 1)
        self.assertTrue(kernel._Analyzer(shapes[0]).IsValid())
        self.assertGreater(len(kernel.tessellate(shapes[0])[1]), 20)

    def test_exact_circular_pattern_builds_valid_solid(self):
        doc = Document("Circular pattern exact B-Rep")
        sketch = doc.add_sketch_rectangle(6, 6, center_x=20)
        doc.add_extrude(sketch.id, 8)
        doc.add_circular_pattern(4, 360, "Z")
        kernel = OpenCascadeKernel()
        shapes = kernel.rebuild_document(doc)
        self.assertEqual(len(shapes), 1)
        report = kernel.validate_shape(shapes[0])
        self.assertTrue(report["is_valid"])
        self.assertGreater(report["volume"], 6 * 6 * 8)
        self.assertEqual(report["solid_count"], 4)

    def test_circular_pattern_rejects_invalid_base_or_axis(self):
        kernel = OpenCascadeKernel()
        base = kernel.create_box(10, 10, 10)
        for args in ((1, 360, "Z"), (3, 0, "Z"), (3, 361, "Z"), (3, 90, "A")):
            with self.assertRaises(ValueError):
                kernel.circular_pattern(base, *args)

    def test_exact_rectangular_pattern_builds_valid_grid(self):
        kernel = OpenCascadeKernel()
        # create_box intentionally returns a preview mesh; pattern operations
        # require an exact OCCT B-Rep shape.
        base = kernel._MakeBox(4.0, 4.0, 4.0).Shape()
        result = kernel.rectangular_pattern(base, 3, 2, 12, 10)
        report = kernel.validate_shape(result)
        self.assertTrue(report["is_valid"])
        self.assertEqual(report["solid_count"], 6)
        self.assertAlmostEqual(report["volume"], 6 * 4 * 4 * 4, places=5)

    def test_rectangular_pattern_rejects_invalid_counts_and_spacing(self):
        kernel = OpenCascadeKernel()
        base = kernel.create_box(4, 4, 4)
        for args in ((1, 1, 10, 10), (11, 10, 10, 10), (2, 2, 0, 10),
                     (2, 2, 10, float("nan")), (True, 2, 10, 10)):
            with self.assertRaises(ValueError):
                kernel.rectangular_pattern(base, *args)

    def test_exact_mirror_builds_valid_solid(self):
        doc = Document("Mirror test")
        sketch = doc.add_sketch_rectangle(10, 8)
        doc.add_extrude(sketch.id, 6)
        doc.add_mirror()
        kernel = OpenCascadeKernel()
        shapes = kernel.rebuild_document(doc)
        self.assertEqual(len(shapes), 1)
        self.assertTrue(kernel._Analyzer(shapes[0]).IsValid())
        # The default centered sketch is symmetric about YZ, so mirroring it
        # correctly produces the same solid rather than extra triangles.
        self.assertGreaterEqual(len(kernel.tessellate(shapes[0])[1]), 12)

    def test_mirror_yz_duplicates_an_offset_solid(self):
        from OCP.gp import gp_Trsf, gp_Vec
        from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
        kernel = OpenCascadeKernel()
        base = kernel._MakeBox(10.0, 8.0, 6.0).Shape()
        move = gp_Trsf()
        move.SetTranslation(gp_Vec(20.0, 0.0, 0.0))
        offset = BRepBuilderAPI_Transform(base, move, True).Shape()
        mirrored = kernel.mirror_yz(offset)
        self.assertTrue(kernel._Analyzer(mirrored).IsValid())
        self.assertGreater(len(kernel.tessellate(mirrored)[1]), 20)

    def test_offset_sketch_pad_and_pocket_rebuild_exactly(self):
        doc = Document("Offset sketch geometry")
        base_sketch = doc.add_sketch_rectangle(20, 10, 30, 15)
        doc.add_extrude(base_sketch.id, 8)
        cut_sketch = doc.add_sketch_rectangle(4, 4, 30, 15)
        doc.add_pocket(cut_sketch.id, 3)
        kernel = OpenCascadeKernel()
        shapes = kernel.rebuild_document(doc)
        self.assertEqual(len(shapes), 1)
        self.assertTrue(kernel._Analyzer(shapes[0]).IsValid())
        vertices, triangles = kernel.tessellate(shapes[0])
        self.assertGreater(len(triangles), 12)
        self.assertAlmostEqual(min(p[0] for p in vertices), 20.0, delta=0.1)
        self.assertAlmostEqual(max(p[0] for p in vertices), 40.0, delta=0.1)
        self.assertAlmostEqual(min(p[1] for p in vertices), 10.0, delta=0.1)
        self.assertAlmostEqual(max(p[1] for p in vertices), 20.0, delta=0.1)

    def test_exact_pad_on_all_reference_planes(self):
        for plane in ("XY", "XZ", "YZ"):
            doc = Document("Reference plane Pad")
            sketch = doc.add_sketch_rectangle(20, 10, 3, 4, plane)
            doc.add_extrude(sketch.id, 8)
            kernel = OpenCascadeKernel()
            shapes = kernel.rebuild_document(doc)
            self.assertEqual(len(shapes), 1)
            self.assertTrue(kernel._Analyzer(shapes[0]).IsValid())
            vertices, _ = kernel.tessellate(shapes[0])
            spans = [max(p[i] for p in vertices) - min(p[i] for p in vertices) for i in range(3)]
            axis = {"XY": 2, "XZ": 1, "YZ": 0}[plane]
            self.assertAlmostEqual(spans[axis], 8.0, delta=0.1)

    def test_loft_rejects_non_finite_coordinates_and_heights(self):
        kernel = OpenCascadeKernel()
        valid = [[(0, 0), (10, 0), (10, 10), (0, 10)],
                 [(0, 0), (8, 0), (8, 8), (0, 8)]]
        for profiles, heights in (
            ([[ (0, 0), (float("inf"), 0), (10, 10), (0, 10)], valid[1]], [0, 10]),
            (valid, [0, float("nan")]),
        ):
            with self.assertRaisesRegex(ValueError, "محدود و معتبر"):
                kernel.loft_profiles(profiles, heights)

    def test_loft_rejects_degenerate_and_self_intersecting_sections(self):
        kernel = OpenCascadeKernel()
        valid = [(0, 0), (10, 0), (10, 10), (0, 10)]
        with self.assertRaisesRegex(ValueError, "سه رأس متمایز"):
            kernel.loft_profiles([[(0, 0), (1, 0), (1, 0), (0, 0)],
                                  [(0, 0), (2, 0), (2, 2), (0, 2)]], [0, 10])
        bow_tie = [(0, 0), (10, 10), (0, 10), (10, 0)]
        with self.assertRaisesRegex(ValueError, "خودتقاطع"):
            kernel.loft_profiles([bow_tie, valid], [0, 10])

    def test_revolve_rejects_non_finite_profile_axis_and_angle(self):
        kernel = OpenCascadeKernel()
        valid = [(5, -4), (10, -4), (10, 4), (5, 4)]
        invalid_cases = (
            ([(5, -4), (float("inf"), -4), (10, 4), (5, 4)], 0, 360),
            (valid, float("nan"), 360),
            (valid, 0, float("inf")),
        )
        for profile, axis, angle in invalid_cases:
            with self.assertRaisesRegex(ValueError, "محدود و معتبر"):
                kernel.revolve_profile(profile, axis, angle)

    def test_revolve_rejects_degenerate_and_self_intersecting_profiles(self):
        kernel = OpenCascadeKernel()
        with self.assertRaisesRegex(ValueError, "سه رأس متمایز"):
            kernel.revolve_profile([(5, 0), (5, 0), (5, 0)], 0)
        bow_tie = [(5, 0), (10, 5), (5, 5), (10, 0)]
        with self.assertRaisesRegex(ValueError, "خودتقاطع"):
            kernel.revolve_profile(bow_tie, 0)

    def test_preview_backend_rejects_step_export(self):
        with self.assertRaises(RuntimeError):
            PreviewMeshKernel().export_step(Document(), "unused.step")

    def test_preview_backend_remains_available(self):
        kernel = PreviewMeshKernel()
        vertices, faces = kernel.create_box(10, 20, 30)
        self.assertEqual((len(vertices), len(faces)), (8, 6))



    def test_exact_loft_rebuilds_valid_solid_through_three_sections_in_any_selection_order(self):
        doc = Document("Three-section Loft test")
        high = doc.add_sketch_rectangle(12, 8, elevation=60)
        low = doc.add_sketch_rectangle(30, 20, elevation=0)
        middle = doc.add_sketch_rectangle(22, 14, elevation=30)
        doc.add_loft([high.id, low.id, middle.id])
        kernel = OpenCascadeKernel()
        shapes = kernel.rebuild_document(doc)
        self.assertEqual(len(shapes), 1)
        self.assertTrue(kernel._Analyzer(shapes[0]).IsValid())
        vertices, triangles = kernel.tessellate(shapes[0])
        self.assertGreater(len(vertices), 12)
        self.assertGreater(len(triangles), 20)
        self.assertAlmostEqual(max(point[2] for point in vertices), 60.0, delta=0.1)

    def test_exact_loft_rebuilds_valid_solid(self):
        doc = Document("Loft exact solid test")
        first = doc.add_sketch_rectangle(30, 20, elevation=0)
        second = doc.add_sketch_rectangle(15, 10, elevation=40)
        doc.add_loft([first.id, second.id])
        kernel = OpenCascadeKernel()
        shapes = kernel.rebuild_document(doc)
        self.assertEqual(len(shapes), 1)
        self.assertFalse(shapes[0].IsNull())
        self.assertTrue(kernel._Analyzer(shapes[0]).IsValid())
        vertices, triangles = kernel.tessellate(shapes[0])
        self.assertGreater(len(vertices), 8)
        self.assertGreater(len(triangles), 12)
        self.assertAlmostEqual(max(point[2] for point in vertices), 40.0, delta=0.1)


    def test_exact_loft_supports_circular_and_mixed_profiles(self):
        circular = Document("Circular section Loft")
        lower = circular.add_sketch_circle(12, elevation=0)
        upper = circular.add_sketch_circle(7, elevation=35)
        circular.add_loft([upper.id, lower.id])
        kernel = OpenCascadeKernel()
        shapes = kernel.rebuild_document(circular)
        self.assertEqual(len(shapes), 1)
        self.assertTrue(kernel._Analyzer(shapes[0]).IsValid())
        vertices, triangles = kernel.tessellate(shapes[0])
        self.assertGreater(len(vertices), 32)
        self.assertGreater(len(triangles), 60)
        self.assertAlmostEqual(max(point[2] for point in vertices), 35.0, delta=0.1)

        mixed = Document("Rectangle to circle Loft")
        base = mixed.add_sketch_rectangle(24, 20, elevation=0)
        top = mixed.add_sketch_circle(8, elevation=40)
        mixed.add_loft([base.id, top.id])
        mixed_shapes = OpenCascadeKernel().rebuild_document(mixed)
        self.assertEqual(len(mixed_shapes), 1)
        self.assertTrue(kernel._Analyzer(mixed_shapes[0]).IsValid())

    def test_positioned_hole_cuts_at_sketch_center(self):
        doc = Document("Positioned hole test")
        base = doc.add_sketch_rectangle(60, 40)
        doc.add_extrude(base.id, 15)
        circle = doc.add_sketch_circle(4, 12, -6)
        doc.add_hole(circle.id, 10)
        kernel = OpenCascadeKernel()
        shapes = kernel.rebuild_document(doc)
        self.assertEqual(len(shapes), 1)
        self.assertTrue(kernel._Analyzer(shapes[0]).IsValid())
        vertices, triangles = kernel.tessellate(shapes[0])
        self.assertGreater(len(triangles), 20)
        self.assertAlmostEqual(min(p[0] for p in vertices), -30.0, delta=0.1)
        self.assertAlmostEqual(max(p[0] for p in vertices), 30.0, delta=0.1)

    def test_pocket_rejects_profile_that_does_not_intersect_base_solid(self):
        kernel = OpenCascadeKernel()
        base = kernel._MakeBox(kernel._Point(-10, -10, -5),
                               kernel._Point(10, 10, 5)).Shape()
        with self.assertRaisesRegex(ValueError, "هیچ ماده‌ای"):
            kernel.cut_profile(base, [(40, 40), (45, 40), (45, 45), (40, 45)], 5, 3)

    def test_hole_rejects_circle_that_does_not_intersect_base_solid(self):
        kernel = OpenCascadeKernel()
        base = kernel._MakeBox(kernel._Point(-10, -10, -5),
                               kernel._Point(10, 10, 5)).Shape()
        with self.assertRaisesRegex(ValueError, "هیچ ماده‌ای"):
            kernel.cut_cylinder(base, 2, 5, 3, 40, 40)

    def test_feature_result_rejects_unchanged_and_invalid_shapes(self):
        from OCP.TopoDS import TopoDS_Shape

        kernel = OpenCascadeKernel()
        base = kernel._MakeBox(kernel._Point(-10, -10, -10),
                               kernel._Point(10, 10, 10)).Shape()
        with self.assertRaisesRegex(ValueError, "هیچ تغییری"):
            kernel._accept_feature_result(base, base, "Fillet")
        with self.assertRaisesRegex(ValueError, "نامعتبر"):
            kernel._accept_feature_result(base, TopoDS_Shape(), "Chamfer")

    def test_fillet_and_chamfer_normalize_occt_builder_exceptions(self):
        kernel = OpenCascadeKernel()
        base = kernel._MakeBox(kernel._Point(-10, -10, -10),
                               kernel._Point(10, 10, 10)).Shape()

        class RaisingBuilder:
            def Add(self, *args):
                return None

            def Build(self):
                raise RuntimeError("synthetic feature failure")

        for factory_name, operation in (("_MakeFillet", "Fillet"),
                                        ("_MakeChamfer", "Chamfer")):
            setattr(kernel, factory_name, lambda shape: RaisingBuilder())
            with self.assertRaisesRegex(ValueError, "synthetic feature failure"):
                if operation == "Fillet":
                    kernel.fillet_edges(base, 1.0, [1])
                else:
                    kernel.chamfer_edges(base, 1.0, [1])

    def test_fillet_and_chamfer_accept_only_selected_edges(self):
        kernel = OpenCascadeKernel()
        shape = kernel._MakeBox(kernel._Point(-10, -10, -10),
                                kernel._Point(10, 10, 10)).Shape()
        edges = kernel._selected_edges(shape)
        self.assertEqual(len(edges), 12)
        fillet = kernel.fillet_edges(shape, 1.0, [1])
        chamfer = kernel.chamfer_edges(shape, 1.0, [1])
        self.assertTrue(kernel._Analyzer(fillet).IsValid())
        self.assertTrue(kernel._Analyzer(chamfer).IsValid())
        self.assertEqual(len(kernel._selected_edges(shape, [1])), 1)

    def test_filleting_and_chamfering_by_topology_reference(self):
        kernel = OpenCascadeKernel()
        shape = kernel._MakeBox(kernel._Point(-10, -10, -10),
                                kernel._Point(10, 10, 10)).Shape()
        catalog = kernel.topology_catalog(shape, "edge")
        reference = catalog[0]["reference"]
        self.assertEqual(len(kernel._selected_edges(shape, edge_references=[reference])), 1)
        fillet = kernel.fillet_edges(shape, 1.0, edge_references=[reference])
        chamfer = kernel.chamfer_edges(shape, 1.0, edge_references=[reference])
        self.assertTrue(kernel._Analyzer(fillet).IsValid())
        self.assertTrue(kernel._Analyzer(chamfer).IsValid())

    def test_topology_reference_selection_rejects_stale_and_ambiguous_inputs(self):
        kernel = OpenCascadeKernel()
        shape = kernel._MakeBox(kernel._Point(-10, -10, -10),
                                kernel._Point(10, 10, 10)).Shape()
        for references in ([], ["missing-reference"], ["same", "same"]):
            with self.assertRaises(ValueError):
                kernel._selected_edges(shape, edge_references=references)
        with self.assertRaisesRegex(ValueError, "هر دو"):
            kernel._selected_edges(shape, [1], ["reference"])

    def test_selected_edge_indices_are_validated(self):
        kernel = OpenCascadeKernel()
        shape = kernel._MakeBox(kernel._Point(-10, -10, -10),
                                kernel._Point(10, 10, 10)).Shape()
        for indices in ([], [0], [13], [1, 1], [1.5]):
            with self.assertRaises(ValueError):
                kernel._selected_edges(shape, indices)

    def test_exact_pocket_and_hole_cut_on_all_principal_planes(self):
        for plane in ("XY", "XZ", "YZ"):
            with self.subTest(plane=plane):
                doc = Document(f"Pocket {plane}")
                base = doc.add_sketch_rectangle(40, 30, plane=plane)
                doc.add_extrude(base.id, 20)
                profile = doc.add_sketch_rectangle(8, 6, plane=plane)
                doc.add_pocket(profile.id, 5)
                kernel = OpenCascadeKernel()
                shapes = kernel.rebuild_document(doc)
                self.assertEqual(len(shapes), 1)
                self.assertTrue(kernel._Analyzer(shapes[0]).IsValid())

                doc = Document(f"Hole {plane}")
                base = doc.add_sketch_rectangle(40, 30, plane=plane)
                doc.add_extrude(base.id, 20)
                circle = doc.add_sketch_circle(3, plane=plane)
                doc.add_hole(circle.id, 5)
                shapes = OpenCascadeKernel().rebuild_document(doc)
                self.assertEqual(len(shapes), 1)
                self.assertTrue(OpenCascadeKernel()._Analyzer(shapes[0]).IsValid())

    def test_boolean_result_validation_reports_null_and_builder_failures(self):
        from OCP.TopoDS import TopoDS_Shape

        kernel = OpenCascadeKernel()
        with self.assertRaisesRegex(ValueError, "نامعتبر"):
            kernel._build_boolean(type("NullBuilder", (), {
                "Build": lambda self: None,
                "IsDone": lambda self: True,
                "Shape": lambda self: TopoDS_Shape(),
            })(), "test")

        class RaisingBuilder:
            def Build(self):
                raise RuntimeError("synthetic OCCT failure")

        with self.assertRaisesRegex(ValueError, "synthetic OCCT failure"):
            kernel._build_boolean(RaisingBuilder(), "test")

    def test_boolean_cut_checks_exact_removed_volume(self):
        kernel = OpenCascadeKernel()
        base = kernel._MakeBox(kernel._Point(-20, -15, 0),
                               kernel._Point(20, 15, 20)).Shape()
        result = kernel.cut_profile(
            base, [(-4, -3), (4, -3), (4, 3), (-4, 3)], 20, 5)
        report = kernel.validate_shape(result)
        self.assertTrue(report["is_valid"])
        self.assertAlmostEqual(report["volume"], 23760.0, places=4)

    def test_boolean_cut_rejects_material_outside_base_shape(self):
        kernel = OpenCascadeKernel()
        base = kernel._MakeBox(40.0, 30.0, 20.0).Shape()
        cutter = kernel._MakeBox(8.0, 6.0, 5.0).Shape()
        cutter_move = kernel._Transform3D()
        cutter_move.SetTranslation(kernel._Vector(0.0, 0.0, 5.0))
        cutter = kernel._Transform(cutter, cutter_move, True).Shape()
        cut_builder = kernel._Cut(base, cutter)
        cut_builder.Build()
        self.assertTrue(cut_builder.IsDone())
        valid_cut = cut_builder.Shape()

        outside = kernel._MakeBox(1.0, 1.0, 1.0).Shape()
        outside_move = kernel._Transform3D()
        outside_move.SetTranslation(kernel._Vector(50.0, 0.0, 0.0))
        outside = kernel._Transform(outside, outside_move, True).Shape()
        fuse = kernel._Fuse(valid_cut, outside)
        fuse.Build()
        self.assertTrue(fuse.IsDone())
        contaminated_result = fuse.Shape()

        with self.assertRaisesRegex(ValueError, "ماده‌ای خارج"):
            kernel._accept_cut_result(base, contaminated_result, "test cut")

    def test_boolean_fuse_checks_that_every_input_is_preserved(self):
        from OCP.gp import gp_Trsf, gp_Vec
        from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform

        kernel = OpenCascadeKernel()
        first = kernel._MakeBox(10.0, 8.0, 6.0).Shape()
        second = kernel._MakeBox(5.0, 4.0, 3.0).Shape()
        move = gp_Trsf()
        move.SetTranslation(gp_Vec(20.0, 0.0, 0.0))
        separated = BRepBuilderAPI_Transform(second, move, True).Shape()

        with self.assertRaisesRegex(ValueError, "هندسه ورودی شماره 2"):
            kernel._accept_fuse_result(first, (first, separated), "test")

        fuse = kernel._Fuse(first, separated)
        fused, _report = kernel._build_boolean(fuse, "test")
        accepted = kernel._accept_fuse_result(fused, (first, separated), "test")
        report = kernel.validate_shape(accepted)
        self.assertTrue(report["is_valid"])
        self.assertEqual(report["solid_count"], 2)
        self.assertAlmostEqual(
            report["volume"],
            kernel._shape_volume(first) + kernel._shape_volume(separated),
            places=5,
        )

        contained = kernel._MakeBox(5.0, 4.0, 3.0).Shape()
        accepted_contained = kernel._accept_fuse_result(
            first, (first, contained), "contained-input"
        )
        self.assertTrue(kernel.validate_shape(accepted_contained)["is_valid"])

    def test_mirror_supports_all_principal_planes_and_offsets(self):
        from OCP.BRepGProp import BRepGProp
        from OCP.GProp import GProp_GProps
        kernel = OpenCascadeKernel()
        base = kernel._MakeBox(10.0, 8.0, 6.0).Shape()
        for plane, offset in (("YZ", 12.0), ("XZ", 15.0), ("XY", 10.0)):
            mirrored = kernel.mirror(base, plane, offset)
            self.assertTrue(kernel._Analyzer(mirrored).IsValid())
            props = GProp_GProps()
            BRepGProp.VolumeProperties_s(mirrored, props)
            self.assertAlmostEqual(props.Mass(), 2.0 * 10.0 * 8.0 * 6.0, delta=1.0e-5)
        with self.assertRaises(ValueError):
            kernel.mirror(base, "AB", 0.0)

    def test_document_rebuild_uses_selected_mirror_plane(self):
        doc = Document("XZ mirror rebuild")
        sketch = doc.add_sketch_rectangle(10, 8, center_x=0, center_y=0)
        doc.add_extrude(sketch.id, 6)
        doc.add_mirror("XZ", 15)
        shapes = OpenCascadeKernel().rebuild_document(doc)
        self.assertEqual(len(shapes), 1)
        self.assertTrue(OpenCascadeKernel()._Analyzer(shapes[0]).IsValid())



    def test_fillet_and_chamfer_modify_only_the_selected_imported_step_body(self):
        for operation, amount in (("fillet", 0.5), ("chamfer", 0.5)):
            with self.subTest(operation=operation), tempfile.TemporaryDirectory() as folder:
                source = Path(folder) / "two_bodies.step"
                writer_kernel = OpenCascadeKernel()
                writer = writer_kernel._StepWriter()
                first = writer_kernel._MakeBox(10.0, 8.0, 6.0).Shape()
                second = writer_kernel._MakeBox(
                    writer_kernel._Point(20.0, 0.0, 0.0),
                    writer_kernel._Point(30.0, 8.0, 6.0),
                ).Shape()
                self.assertEqual(writer.Transfer(first, writer_kernel._StepAsIs),
                                 writer_kernel._StepDone)
                self.assertEqual(writer.Transfer(second, writer_kernel._StepAsIs),
                                 writer_kernel._StepDone)
                self.assertEqual(writer.Write(str(source)), writer_kernel._StepDone)

                kernel = OpenCascadeKernel()
                imported_bodies = kernel.import_step(source)
                edge_reference = kernel.topology_catalog(imported_bodies[1], "edge")[0]["reference"]
                doc = Document("Target one imported body")
                imported_feature = doc.add_imported_step(source)
                if operation == "fillet":
                    doc.add_fillet(amount, edge_references=[edge_reference],
                                   target_id=imported_feature.id, target_body_index=1)
                else:
                    doc.add_chamfer(amount, edge_references=[edge_reference],
                                    target_id=imported_feature.id, target_body_index=1)

                rebuilt_kernel = OpenCascadeKernel()
                result = rebuilt_kernel.rebuild_document(doc)
                self.assertEqual(len(result), 2)
                reports = [rebuilt_kernel.validate_shape(shape) for shape in result]
                self.assertTrue(all(report["is_valid"] for report in reports))
                self.assertAlmostEqual(reports[0]["volume"], 480.0, delta=1.0e-5)
                self.assertLess(reports[1]["volume"], 480.0)
                self.assertEqual(
                    rebuilt_kernel.last_rebuild_body_sources,
                    [{"feature_id": doc.features[-1].id, "body_index": 0},
                     {"feature_id": doc.features[-1].id, "body_index": 1}],
                )

    def test_pocket_and_hole_modify_only_the_selected_imported_step_body(self):
        for operation in ("pocket", "hole"):
            with self.subTest(operation=operation), tempfile.TemporaryDirectory() as folder:
                source = Path(folder) / "two_bodies.step"
                writer_kernel = OpenCascadeKernel()
                writer = writer_kernel._StepWriter()
                first = writer_kernel._MakeBox(10.0, 8.0, 6.0).Shape()
                second = writer_kernel._MakeBox(
                    writer_kernel._Point(20.0, 0.0, 0.0),
                    writer_kernel._Point(30.0, 8.0, 6.0),
                ).Shape()
                self.assertEqual(writer.Transfer(first, writer_kernel._StepAsIs),
                                 writer_kernel._StepDone)
                self.assertEqual(writer.Transfer(second, writer_kernel._StepAsIs),
                                 writer_kernel._StepDone)
                self.assertEqual(writer.Write(str(source)), writer_kernel._StepDone)

                doc = Document("Cut one imported STEP body")
                imported = doc.add_imported_step(source)
                if operation == "pocket":
                    sketch = doc.add_sketch_rectangle(
                        3.0, 3.0, center_x=25.0, center_y=4.0,
                        plane="XY", elevation=6.0)
                    doc.add_pocket(sketch.id, 2.0, target_id=imported.id,
                                   target_body_index=1)
                else:
                    sketch = doc.add_sketch_circle(
                        1.0, center_x=25.0, center_y=4.0,
                        plane="XY", elevation=6.0)
                    doc.add_hole(sketch.id, 2.0, target_id=imported.id,
                                 target_body_index=1)

                kernel = OpenCascadeKernel()
                result = kernel.rebuild_document(doc)
                self.assertEqual(len(result), 2)
                reports = [kernel.validate_shape(shape) for shape in result]
                self.assertTrue(all(report["is_valid"] for report in reports))
                self.assertAlmostEqual(reports[0]["volume"], 480.0, delta=1e-5)
                self.assertLess(reports[1]["volume"], 480.0)
                self.assertEqual(
                    kernel.last_rebuild_body_sources,
                    [{"feature_id": doc.features[-1].id, "body_index": 0},
                     {"feature_id": doc.features[-1].id, "body_index": 1}],
                )

    def test_targeted_pad_fuses_into_only_selected_imported_step_body(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "two_bodies.step"
            writer_kernel = OpenCascadeKernel()
            writer = writer_kernel._StepWriter()
            first = writer_kernel._MakeBox(10.0, 8.0, 6.0).Shape()
            second = writer_kernel._MakeBox(
                writer_kernel._Point(20.0, 0.0, 0.0),
                writer_kernel._Point(30.0, 8.0, 6.0),
            ).Shape()
            self.assertEqual(writer.Transfer(first, writer_kernel._StepAsIs),
                             writer_kernel._StepDone)
            self.assertEqual(writer.Transfer(second, writer_kernel._StepAsIs),
                             writer_kernel._StepDone)
            self.assertEqual(writer.Write(str(source)), writer_kernel._StepDone)

            doc = Document("Pad into selected imported STEP body")
            imported = doc.add_imported_step(source)
            sketch = doc.add_sketch_rectangle(
                4.0, 4.0, center_x=31.0, center_y=4.0, plane="XY")
            doc.add_extrude(sketch.id, 3.0, target_id=imported.id,
                            target_body_index=1)

            kernel = OpenCascadeKernel()
            result = kernel.rebuild_document(doc)
            self.assertEqual(len(result), 2)
            reports = [kernel.validate_shape(shape) for shape in result]
            self.assertTrue(all(report["is_valid"] for report in reports))
            self.assertAlmostEqual(reports[0]["volume"], 480.0, delta=1e-5)
            self.assertAlmostEqual(reports[1]["volume"], 516.0, delta=1e-5)
            self.assertEqual(
                kernel.last_rebuild_body_sources,
                [{"feature_id": doc.features[-1].id, "body_index": 0},
                 {"feature_id": doc.features[-1].id, "body_index": 1}],
            )

    def test_targeted_loft_fuses_into_only_selected_imported_step_body(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "two_bodies.step"
            writer_kernel = OpenCascadeKernel()
            writer = writer_kernel._StepWriter()
            first = writer_kernel._MakeBox(10.0, 8.0, 6.0).Shape()
            second = writer_kernel._MakeBox(
                writer_kernel._Point(20.0, 0.0, 0.0),
                writer_kernel._Point(30.0, 8.0, 6.0),
            ).Shape()
            self.assertEqual(writer.Transfer(first, writer_kernel._StepAsIs),
                             writer_kernel._StepDone)
            self.assertEqual(writer.Transfer(second, writer_kernel._StepAsIs),
                             writer_kernel._StepDone)
            self.assertEqual(writer.Write(str(source)), writer_kernel._StepDone)

            doc = Document("Loft into selected imported STEP body")
            imported = doc.add_imported_step(source)
            lower = doc.add_sketch_rectangle(
                4.0, 4.0, center_x=25.0, center_y=4.0, plane="XY", elevation=6.0)
            upper = doc.add_sketch_rectangle(
                4.0, 4.0, center_x=25.0, center_y=4.0, plane="XY", elevation=10.0)
            doc.add_loft([lower.id, upper.id], target_id=imported.id,
                         target_body_index=1)

            kernel = OpenCascadeKernel()
            result = kernel.rebuild_document(doc)
            self.assertEqual(len(result), 2)
            reports = [kernel.validate_shape(shape) for shape in result]
            self.assertTrue(all(report["is_valid"] for report in reports))
            self.assertAlmostEqual(reports[0]["volume"], 480.0, delta=1e-5)
            self.assertGreater(reports[1]["volume"], 480.0)
            self.assertEqual(
                kernel.last_rebuild_body_sources,
                [{"feature_id": doc.features[-1].id, "body_index": 0},
                 {"feature_id": doc.features[-1].id, "body_index": 1}],
            )

    def test_targeted_revolve_fuses_into_only_selected_imported_step_body(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "two_bodies.step"
            writer_kernel = OpenCascadeKernel()
            writer = writer_kernel._StepWriter()
            first = writer_kernel._MakeBox(10.0, 8.0, 6.0).Shape()
            second = writer_kernel._MakeBox(
                writer_kernel._Point(20.0, 0.0, 0.0),
                writer_kernel._Point(30.0, 8.0, 6.0),
            ).Shape()
            self.assertEqual(writer.Transfer(first, writer_kernel._StepAsIs),
                             writer_kernel._StepDone)
            self.assertEqual(writer.Transfer(second, writer_kernel._StepAsIs),
                             writer_kernel._StepDone)
            self.assertEqual(writer.Write(str(source)), writer_kernel._StepDone)

            doc = Document("Revolve into selected imported STEP body")
            imported = doc.add_imported_step(source)
            sketch = doc.add_sketch_rectangle(
                5.0, 4.0, center_x=22.0, center_y=3.0,
                plane="XZ", elevation=0.0)
            doc.add_revolve(sketch.id, target_id=imported.id, target_body_index=1)

            kernel = OpenCascadeKernel()
            result = kernel.rebuild_document(doc)
            self.assertEqual(len(result), 2)
            reports = [kernel.validate_shape(shape) for shape in result]
            self.assertTrue(all(report["is_valid"] for report in reports))
            self.assertAlmostEqual(reports[0]["volume"], 480.0, delta=1e-5)
            self.assertGreater(reports[1]["volume"], 480.0)
            self.assertEqual(
                kernel.last_rebuild_body_sources,
                [{"feature_id": doc.features[-1].id, "body_index": 0},
                 {"feature_id": doc.features[-1].id, "body_index": 1}],
            )

    def test_pattern_and_mirror_modify_only_the_selected_imported_step_body(self):
        for operation in ("linear_pattern", "circular_pattern", "mirror"):
            with self.subTest(operation=operation), tempfile.TemporaryDirectory() as folder:
                source = Path(folder) / "two_bodies.step"
                writer_kernel = OpenCascadeKernel()
                writer = writer_kernel._StepWriter()
                first = writer_kernel._MakeBox(10.0, 8.0, 6.0).Shape()
                second = writer_kernel._MakeBox(
                    writer_kernel._Point(20.0, 0.0, 0.0),
                    writer_kernel._Point(30.0, 8.0, 6.0),
                ).Shape()
                self.assertEqual(writer.Transfer(first, writer_kernel._StepAsIs),
                                 writer_kernel._StepDone)
                self.assertEqual(writer.Transfer(second, writer_kernel._StepAsIs),
                                 writer_kernel._StepDone)
                self.assertEqual(writer.Write(str(source)), writer_kernel._StepDone)

                kernel = OpenCascadeKernel()
                imported = kernel.import_step(source)
                doc = Document("Target individual STEP body")
                feature = doc.add_imported_step(source)
                if operation == "linear_pattern":
                    doc.add_linear_pattern(2, 20.0, target_id=feature.id,
                                           target_body_index=1)
                elif operation == "circular_pattern":
                    doc.add_circular_pattern(2, 90.0, "Z", target_id=feature.id,
                                             target_body_index=1)
                else:
                    doc.add_mirror("XY", 0.0, target_id=feature.id,
                                   target_body_index=1)

                rebuilt = OpenCascadeKernel()
                result = rebuilt.rebuild_document(doc)
                self.assertEqual(len(result), 2)
                reports = [rebuilt.validate_shape(shape) for shape in result]
                self.assertTrue(all(report["is_valid"] for report in reports))
                self.assertAlmostEqual(reports[0]["volume"], 480.0, delta=1.0e-5)
                self.assertAlmostEqual(reports[1]["volume"], 960.0, delta=1.0e-4)
                self.assertEqual(
                    rebuilt.last_rebuild_body_sources,
                    [{"feature_id": doc.features[-1].id, "body_index": 0},
                     {"feature_id": doc.features[-1].id, "body_index": 1}],
                )

if __name__ == "__main__":
    unittest.main()
