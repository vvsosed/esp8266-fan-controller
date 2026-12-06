import os
import pathlib
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import gen

FILES = ("fan_controller.kicad_sch", "fan_controller.kicad_pcb", "fan_controller.kicad_pro")


class GenTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.full, cls.quick = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        gen.write_all(cls.full)                       # with the exports (about 20 s), shared by the tests below
        gen.write_all(cls.quick, quick=True)

    def test_deterministic(self):
        for name in FILES:
            self.assertEqual((self.full / name).read_bytes(), (self.quick / name).read_bytes(), name)

    def test_committed_files_current(self):
        """The committed project files and every file in out/ are what gen.py writes today; rerun it after a change.
        The renders are compared only on the desk that made them: GitHub's runner rasterises them a little differently,
        so under CI they only have to exist."""
        stale = [name for name in FILES if (self.full / name).read_bytes() != (HERE.parent / name).read_bytes()]
        for f in sorted((self.full / "out").iterdir()):
            c = HERE.parent / "out" / f.name
            if not f.is_file():
                continue
            if f.suffix == ".png" and os.environ.get("CI") == "true":
                if not (c.is_file() and c.stat().st_size and f.stat().st_size):
                    stale.append("out/" + f.name)
            elif not (c.is_file() and c.read_bytes() == f.read_bytes()):
                stale.append("out/" + f.name)
        self.assertEqual(stale, [])

    def test_outputs_exist(self):
        out = HERE.parent / "out"
        for name in ("schematic.pdf", "bom.csv", "gerbers.zip", "board-top.png", "board-bottom.png", "erc.txt", "drc.txt"):
            self.assertTrue((out / name).stat().st_size > 0, name)
        names = zipfile.ZipFile(out / "gerbers.zip").namelist()
        self.assertTrue(any(n.endswith(("-F_Cu.gtl", "-F_Cu.gbr")) for n in names), names)    # Protel or KiCad extensions
        self.assertTrue(any(n.endswith(".drl") for n in names), names)
        self.assertTrue(any(n.endswith(".gbrjob") for n in names), names)
        self.assertIn("MF-R250", (out / "bom.csv").read_text())


class ReportOrderTest(unittest.TestCase):
    """Builds of the same KiCad run the DRC tests in different orders (the desk's package lists silk_overlap first, the CI
    image silk_edge_clearance), so drc.txt lists its violations by kind, each kind in KiCad's own order."""
    HEAD = "** Drc report for b.kicad_pcb **\n\n** Found 4 DRC violations **\n"
    TAIL = "\n** Found 0 unconnected pads **\n\n** Found 0 Footprint errors **\n"

    @staticmethod
    def block(kind, at):
        return f"[{kind}]: text\n    Rule: board setup constraints silk; warning\n    @({at}): item\n"

    def test_sorted_by_kind_keeping_kicads_order_within_a_kind(self):
        b = self.block
        given = self.HEAD + b("silk_overlap", 1) + b("silk_edge_clearance", 2) + b("silk_overlap", 3) + b("clearance", 4) + self.TAIL
        want = self.HEAD + b("clearance", 4) + b("silk_edge_clearance", 2) + b("silk_overlap", 1) + b("silk_overlap", 3) + self.TAIL
        self.assertEqual(gen.sort_violations(given), want)

    def test_one_kind_or_none_left_alone(self):
        one = self.HEAD + self.block("silk_edge_clearance", 2) + self.block("silk_edge_clearance", 1) + self.TAIL
        none = "** Found 0 DRC violations **\n" + self.TAIL
        self.assertEqual(gen.sort_violations(one), one)
        self.assertEqual(gen.sort_violations(none), none)


if __name__ == "__main__":
    unittest.main()
