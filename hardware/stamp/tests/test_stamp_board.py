import pathlib
import sys
import tempfile
import unittest
from pathlib import Path

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import factory              # noqa: E402,F401  (first: puts hardware/kicad on the path)
import pcbnew               # noqa: E402
import rules                # noqa: E402
import stamp_board          # noqa: E402
import stamp_gen            # noqa: E402
import stamp_layout         # noqa: E402
import stamp_netlist        # noqa: E402


def mm(v):
    return round(pcbnew.ToMM(v), 4)


def zones(b):
    return [b.Zones()[i] for i in range(len(b.Zones()))]


def size(pad):
    try:
        s = pad.GetSize(pcbnew.PADSTACK.ALL_LAYERS)
    except TypeError:                                          # builds before KiCad 10 take no layer
        s = pad.GetSize()
    return mm(s.x), mm(s.y)


class BoardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = Path(tempfile.mkdtemp())
        stamp_gen.write_files(cls.out)
        cls.b = pcbnew.LoadBoard(str(cls.out / stamp_gen.FILES[1]))
        cls.rep = stamp_gen.drc(cls.out)

    def test_outline_holes_and_no_fills(self):
        d = self.b.Drawings()
        edge = [d[i].Cast() for i in range(len(d)) if d[i].GetLayer() == pcbnew.Edge_Cuts]
        self.assertEqual(len(edge), 1)
        self.assertEqual((mm(edge[0].GetEnd().x), mm(edge[0].GetEnd().y)), (100.0, 70.0))
        self.assertEqual([z for z in zones(self.b) if not z.GetIsRuleArea()], [])
        for ref, (x, y) in stamp_layout.HOLES.items():
            fp = self.b.FindFootprintByReference(ref)
            self.assertEqual((mm(fp.GetPosition().x), mm(fp.GetPosition().y)), (x, y))
            self.assertEqual([fp.Pads()[i].GetAttribute() for i in range(len(fp.Pads()))], [pcbnew.PAD_ATTRIB_NPTH])

    def test_no_copper_closer_than_the_gap(self):
        """Pads only, on the unrouted board: within a footprint and between footprints."""
        bad = [v for v in self.rep["violations"] if v["severity"] == "error"]
        self.assertEqual([(v["type"], v["description"]) for v in bad], [])

    def test_narrowed_pads_are_long_ovals_and_the_rest_keep_their_size(self):
        for ref in ("J1", "J3", "Q3", "R3", "C1"):
            for p in stamp_board.pads(self.b, ref):
                w, h = sorted(size(p))
                self.assertAlmostEqual(w, 1.5, places=3, msg=ref)
                self.assertGreaterEqual(h, stamp_layout.PAD_LONG, ref)
        self.assertEqual(sorted(size(stamp_board.pads(self.b, "R1.1")[0])), [1.6, 1.6])
        self.assertEqual(mm(stamp_board.pads(self.b, "J3.1")[0].GetDrillSizeX()), 1.0)

    def test_module_has_only_its_side_pads(self):
        self.assertEqual(len(self.b.FindFootprintByReference("U1").Pads()), 16)

    def test_back_only_pads_have_no_front_copper(self):
        """On the generator's board: KiCad's loader puts plated pads back on both sides, so the file can't hold this."""
        b = stamp_board.build()
        for spec in stamp_layout.BACK_ONLY:
            for p in stamp_board.pads(b, spec):
                self.assertFalse(p.IsOnLayer(pcbnew.F_Cu), spec)
                self.assertTrue(p.IsOnLayer(pcbnew.B_Cu), spec)

    def test_front_keepouts_cover_each_back_only_pad(self):
        """The front copper KiCad gives a back-only pad when it loads the file lies wholly inside its front keep-out.
        The buttons have two pads of each number, so two areas share a name: the pad must lie inside one of them."""
        areas = {}
        for z in zones(self.b):
            if z.GetIsRuleArea():
                areas.setdefault(z.GetZoneName(), []).append(z)
        for spec in stamp_layout.BACK_ONLY:
            for p in stamp_board.pads(self.b, spec):
                name = f"front {p.GetParentFootprint().GetReference()}.{p.GetNumber()}"
                shape = pcbnew.SHAPE_POLY_SET()
                p.TransformShapeToPolygon(shape, pcbnew.B_Cu, 0, pcbnew.FromMM(0.005), pcbnew.ERROR_INSIDE)
                outline = shape.Outline(0)
                points = [outline.CPoint(k) for k in range(outline.PointCount())]
                self.assertTrue(any(all(z.Outline().Contains(q) for q in points) for z in areas[name]), name)

    def test_sensor_headers_are_turned_alike(self):
        """J6 and J8 plug the same sensor cable either way: the same rotation, the same net on each pin number and
        the pins in the same order by position (a reversed sensor supply is the hazard)."""
        b = stamp_board.build()
        j6, j8 = b.FindFootprintByReference("J6"), b.FindFootprintByReference("J8")
        self.assertEqual(j6.GetOrientationDegrees() % 360, j8.GetOrientationDegrees() % 360)
        nets = lambda fp: {fp.Pads()[i].GetNumber(): fp.Pads()[i].GetNetname() for i in range(len(fp.Pads()))}
        self.assertEqual(nets(j6), nets(j8))
        order = lambda fp: [fp.Pads()[i].GetNumber() for i in sorted(
            range(len(fp.Pads())), key=lambda i: (fp.Pads()[i].GetPosition().x, fp.Pads()[i].GetPosition().y))]
        self.assertEqual(order(j6), order(j8))

    def test_keepouts(self):
        names = [z.GetZoneName() for z in zones(self.b) if z.GetIsRuleArea()]
        back = sum(len(stamp_board.pads(self.b, s)) for s in stamp_layout.BACK_ONLY)
        self.assertEqual(sum(n.startswith("front ") for n in names), back)
        self.assertEqual(sum(n.startswith("hole ") for n in names), 4)
        self.assertEqual(sum(n.startswith("links ") for n in names), len(stamp_netlist.PARTS) - 5)   # not U1, not the holes
        self.assertIn("module front", names)
        self.assertIn("module links", names)

    def test_parity_clean(self):
        self.assertEqual(self.rep["schematic_parity"], [])

    def test_front_track_over_a_back_only_hole_is_an_error(self):
        """Review Focus 1: KiCad alone would call this track connected."""
        b = stamp_board.build()
        c = stamp_board.pads(b, "J1.1")[0].GetPosition()
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(pcbnew.VECTOR2I(c.x - pcbnew.FromMM(3), c.y)); t.SetEnd(c)
        t.SetWidth(pcbnew.FromMM(2.0)); t.SetLayer(pcbnew.F_Cu); t.SetNet(stamp_board.pads(b, "J1.1")[0].GetNet())
        b.Add(t)
        out = Path(tempfile.mkdtemp())
        stamp_gen.write_files(out)
        pcbnew.SaveBoard(str(out / stamp_gen.FILES[1]), b)
        self.assertIn("items_not_allowed", [v["type"] for v in stamp_gen.drc(out)["violations"] if v["severity"] == "error"])


class RoutedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = Path(tempfile.mkdtemp())
        stamp_gen.write_files(cls.out)
        cls.problems = stamp_gen.check(cls.out)
        cls.b = pcbnew.LoadBoard(str(cls.out / stamp_gen.FILES[1]))

    def test_clean(self):
        self.assertEqual(self.problems, [])

    def test_link_count_is_the_recorded_ceiling(self):
        self.assertEqual(rules.links(self.b, stamp_layout)[1], stamp_layout.LINK_CEILING)
        self.assertGreaterEqual(stamp_layout.LINK_CEILING, 2)        # TX and RX cannot do without

    def test_neck_limit_only_tightens(self):
        self.assertLessEqual(stamp_layout.NECK_MAX, 15.0)
        self.assertLessEqual(rules.necks(self.b, stamp_layout)[1]["longest"], stamp_layout.NECK_MAX)


if __name__ == "__main__":
    unittest.main()
