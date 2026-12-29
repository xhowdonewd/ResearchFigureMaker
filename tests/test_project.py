import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
from main import FigureDocument, QImage, read_project, write_project


class ProjectTests(unittest.TestCase):
    def test_grid_preserves_slots(self):
        doc = FigureDocument()
        doc.slots[1].path = "original.png"
        doc.slots[1].zoom = 2
        doc.insert_grid("column", 1)
        self.assertEqual(doc.slots[2].path, "original.png")
        self.assertEqual(doc.slots[2].zoom, 2)
        self.assertEqual(doc.slots[1].path, "")
        doc.insert_grid("row", 0)
        self.assertEqual(doc.slots[5].path, "original.png")

    def test_portable_roundtrip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            image = QImage(32, 25, QImage.Format_RGB32)
            image.fill(0xff108266)
            for suffix in ["png", "jpg", "webp", "tiff"]:
                source = path / ("input." + suffix)
                self.assertTrue(image.save(str(source)))
                doc = FigureDocument()
                doc.slots[0].path = doc.slots[1].nested_path = str(source)
                target = path / "portable.sfig"
                write_project(target, doc.to_dict(), True)
                encoded = json.loads(target.read_text(encoding="utf-8"))
                self.assertEqual(len(encoded["embedded_images"]), 1)
                self.assertNotIn(str(path), str(encoded))
                restored, portable = read_project(target, folder)
                self.assertTrue(portable)
                self.assertEqual(restored.slots[0].path, restored.slots[1].nested_path)
                self.assertEqual(Path(restored.slots[0].path).read_bytes(), source.read_bytes())
                self.assertEqual(doc.slots[0].path, str(source))

    def test_legacy(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder, "old.sfig")
            project.write_text('{"rows":1,"columns":1,"slots":[{"path":"a.png"}]}', encoding="utf-8")
            doc, portable = read_project(project, folder)
            self.assertFalse(portable)
            self.assertEqual(doc.column_label_position, "bottom")
            self.assertEqual(doc.slots[0].path, "a.png")


if __name__ == "__main__":
    unittest.main()
