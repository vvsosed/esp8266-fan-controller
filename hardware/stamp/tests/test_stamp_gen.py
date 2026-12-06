import pathlib
import sys
import tempfile
import unittest
from pathlib import Path

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import factory              # noqa: E402,F401  (first: puts hardware/kicad on the path)
import stamp_gen            # noqa: E402


class GenTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.full, cls.quick = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        cls.problems = stamp_gen.write_all(cls.full)           # with the exports, shared by the tests below
        stamp_gen.write_all(cls.quick, quick=True)

    def test_clean(self):
        self.assertEqual(self.problems, [])

    def test_deterministic(self):
        for name in stamp_gen.FILES:
            self.assertEqual((self.full / name).read_bytes(), (self.quick / name).read_bytes(), name)

    def test_committed_files_current(self):
        """The committed project files and every file in out/ are what stamp_gen.py writes today; rerun it after a change."""
        stale = [n for n in stamp_gen.FILES if (self.full / n).read_bytes() != (HERE.parent / n).read_bytes()]
        for f in sorted((self.full / "out").iterdir()):
            c = HERE.parent / "out" / f.name
            if f.is_file() and not (c.is_file() and c.read_bytes() == f.read_bytes()):
                stale.append("out/" + f.name)
        self.assertEqual(stale, [])

    def test_exports_twice_are_identical(self):
        """Once undated, the drill map's PDF carries no time; if this fails, export the map as SVG."""
        again = Path(tempfile.mkdtemp())
        stamp_gen.write_all(again)
        for f in sorted((self.full / "out").iterdir()):
            if f.is_file():
                self.assertEqual(f.read_bytes(), (again / "out" / f.name).read_bytes(), f.name)

    def test_outputs_exist(self):
        for name in ("erc.txt", "drc.txt", "build.txt", "copper.scad", "assembly.svg", "drill.drl", "drill-map.pdf"):
            self.assertTrue((HERE.parent / "out" / name).stat().st_size > 0, name)


if __name__ == "__main__":
    unittest.main()
