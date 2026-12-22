import tempfile
import unittest
from pathlib import Path
from farsicad.model import Document, box_mesh

class DocumentTests(unittest.TestCase):
    def test_add_undo_redo(self):
        doc=Document(); doc.add_box(10,20,30)
        self.assertEqual(len(doc.features),1)
        self.assertTrue(doc.undo()); self.assertEqual(len(doc.features),0)
        self.assertTrue(doc.redo()); self.assertEqual(doc.features[0].parameters["z"],30)
    def test_update_undo(self):
        doc=Document(); f=doc.add_box(10,10,10); doc.update_feature(f.id,{"x":20,"y":10,"z":10})
        self.assertEqual(doc.features[0].parameters["x"],20)
        doc.undo(); self.assertEqual(doc.features[0].parameters["x"],10)
    def test_save_load(self):
        doc=Document("آزمایش"); doc.add_box(12,13,14)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"part.fcd"; doc.save(p); loaded=Document.load(p)
            self.assertEqual(loaded.name,"آزمایش"); self.assertEqual(loaded.features[0].parameters["y"],13)
    def test_mesh_topology(self):
        vertices,faces=box_mesh(1,2,3)
        self.assertEqual(len(vertices),8); self.assertEqual(len(faces),6)
    def test_invalid_dimensions(self):
        with self.assertRaises(ValueError): Document().add_box(0,2,3)

if __name__=="__main__": unittest.main()
