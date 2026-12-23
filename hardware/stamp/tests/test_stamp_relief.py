import contextlib
import io
import pathlib
import struct
import sys
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import factory              # noqa: E402,F401  (first: puts hardware/kicad on the path)
import pcbnew               # noqa: E402
import relief               # noqa: E402
import stamp_board          # noqa: E402
import stamp_gen            # noqa: E402
import stamp_layout         # noqa: E402


def mm(v):
    return round(pcbnew.ToMM(v), 4)


class ReliefTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = stamp_board.build()
        cls.front, cls.back = relief.face(cls.b, "front"), relief.face(cls.b, "back")
        cls.W, cls.H = stamp_layout.BOARD

    def at(self, face, x, y):
        return face.Contains(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))

    def copper_pads(self, layer):
        """FlashLayer, not IsOnLayer: KiCad puts the mounting holes' NPTH pads on every copper layer, with no copper."""
        fps = self.b.GetFootprints()
        return [p for i in range(len(fps)) for p in (fps[i].Pads()[j] for j in range(len(fps[i].Pads()))) if p.FlashLayer(layer)]

    def test_front_is_mirrored_and_back_is_not(self):
        """Review Focus 2."""
        unmirrored = 0
        for p in self.copper_pads(pcbnew.F_Cu):
            x, y = mm(p.GetPosition().x), mm(p.GetPosition().y)
            self.assertTrue(self.at(self.front, self.W - x, self.H - y), p.GetParentFootprint().GetReference())
            unmirrored += self.at(self.front, x, self.H - y)
        self.assertLess(unmirrored, len(self.copper_pads(pcbnew.F_Cu)))      # the board is not symmetric
        for p in self.copper_pads(pcbnew.B_Cu):
            x, y = mm(p.GetPosition().x), mm(p.GetPosition().y)
            self.assertTrue(self.at(self.back, x, self.H - y))

    def test_back_only_pads_leave_nothing_on_the_front_stamp(self):
        for spec in stamp_layout.BACK_ONLY:
            for p in stamp_board.pads(self.b, spec):
                x, y = mm(p.GetPosition().x), mm(p.GetPosition().y)
                self.assertFalse(self.at(self.front, self.W - x, self.H - y), spec)

    def test_guide_holes_have_no_copper_and_links_are_on_both_stamps(self):
        for side, face in (("front", self.front), ("back", self.back)):
            for x, y in stamp_layout.HOLES.values():
                self.assertFalse(self.at(face, *relief.to_face(side, x, y)), (side, x, y))
            for x, y in [(mm(v.GetPosition().x), mm(v.GetPosition().y)) for v in (self.b.Tracks()[i].Cast() for i in range(len(self.b.Tracks())))
                         if v.GetClass() == "PCB_VIA"]:
                self.assertTrue(self.at(face, *relief.to_face(side, x, y)), (side, x, y))

    def test_both_cut_corners_sit_over_the_same_board_corner(self):
        """Review Focus 2."""
        self.assertEqual(relief.corner("front"), (self.W, self.H))
        self.assertEqual(relief.corner("back"), (0.0, self.H))

    def test_scad_data(self):
        s = relief.scad(self.b)
        self.assertEqual(s, relief.scad(stamp_board.build()))
        for needle in ("BOARD = [100, 70];", "module front_copper()", "module back_copper()", "HOLES_FRONT = [[96, 66]", "CORNER_BACK = [0, 70];"):
            self.assertIn(needle, s)

    def test_committed_copper_is_current(self):
        self.assertEqual((HERE.parent / "out" / "copper.scad").read_text(encoding="utf-8"), relief.scad(self.b))

    def test_stamp_scad_guards_the_offset(self):
        """Review Focus 5."""
        s = (HERE.parent / "stamp.scad").read_text()
        self.assertIn("assert(abs(grow) <= 0.25", s)
        self.assertIn("include <out/copper.scad>", s)

    def test_stl_box(self):                       # a binary STL of one triangle (0,0,0) (2,0,0) (0,3,1)
        path = pathlib.Path(tempfile.mkdtemp()) / "one.stl"
        path.write_bytes(bytes(80) + struct.pack("<I12fH", 1, 0, 0, 0, 0, 0, 0, 2, 0, 0, 0, 3, 1, 0))
        self.assertEqual(relief.stl_box(path), (0.0, 0.0, 0.0, 2.0, 3.0, 1.0))

    def test_stl_without_openscad_raises_missing(self):
        with mock.patch("shutil.which", return_value=None), self.assertRaises(relief.Missing):
            relief.stl(tempfile.mkdtemp(), "front")

    def test_missing_openscad_is_one_line_and_exit_2(self):
        """Review Focus 3."""
        with mock.patch("shutil.which", return_value=None), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(stamp_gen.main(["--quick", "--stl"]), 2)
        self.assertEqual(out.getvalue().strip().splitlines()[-1], "OpenSCAD not found: install it to build the stamp models")

    def test_stl_is_not_built_for_a_board_that_failed_its_checks(self):
        with mock.patch("stamp_gen.write_all", return_value=["DRC: something"]), \
                mock.patch("shutil.which", return_value="/usr/bin/openscad"), \
                mock.patch("relief.stl") as stl, mock.patch("relief.write") as write, \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(stamp_gen.main(["--stl"]), 1)
        stl.assert_not_called()
        write.assert_not_called()
        self.assertIn("no stamp models built", out.getvalue())


if __name__ == "__main__":
    unittest.main()
