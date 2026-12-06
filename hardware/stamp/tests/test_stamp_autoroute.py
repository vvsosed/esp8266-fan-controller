import contextlib
import io
import pathlib
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import factory              # noqa: E402,F401  (first: puts hardware/kicad on the path)
import pcbnew               # noqa: E402
import autoroute            # noqa: E402
from test_stamp_rules import track          # noqa: E402


def empty():
    b = pcbnew.CreateEmptyBoard()
    b.Add(pcbnew.NETINFO_ITEM(b, "A"))
    return b


def via(b, net, at):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(at[0]), pcbnew.FromMM(at[1])))
    v.SetNet(b.FindNet(net))
    b.Add(v)


class AutorouteTest(unittest.TestCase):
    def test_added_leaves_out_the_fixed_routes(self):
        fixed, b = empty(), empty()
        track(fixed, "A", pcbnew.F_Cu, (10, 10), (20, 10), 2.0)
        track(b, "A", pcbnew.F_Cu, (20, 10), (10, 10), 2.0)
        track(b, "A", pcbnew.B_Cu, (20, 10), (20, 30), 2.0)
        via(b, "A", (20, 10))
        routes, vias = autoroute.added(b, fixed)
        self.assertEqual(routes, [("A", "B.Cu", [(20.0, 10.0), (20.0, 30.0)], 2.0)])
        self.assertEqual(vias, [("A", (20.0, 10.0))])

    def test_text_is_importable_and_stable(self):
        routes = [("B", "F.Cu", [(1.0, 2.0), (3.0, 2.0)], 2.0), ("A", "B.Cu", [(20.0, 10.0), (20.0, 30.0)], 2.0)]
        s = autoroute.text(routes, [("A", (20.0, 10.0))])
        ns = {}
        exec(s, ns)
        self.assertEqual(ns["ROUTES"], sorted(routes))
        self.assertEqual(ns["VIAS"], [("A", (20.0, 10.0))])
        self.assertEqual(s, autoroute.text(list(reversed(routes)), [("A", (20.0, 10.0))]))

    def test_edge_band_covers_the_edge_on_both_layers(self):
        b = empty()
        for a, c in (((0, 0), (40, 0)), ((40, 0), (40, 30)), ((40, 30), (0, 30)), ((0, 30), (0, 0))):
            seg = pcbnew.PCB_SHAPE(b)
            seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
            seg.SetLayer(pcbnew.Edge_Cuts)
            seg.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(a[0]), pcbnew.FromMM(a[1])))
            seg.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(c[0]), pcbnew.FromMM(c[1])))
            b.Add(seg)
        areas = autoroute.edge_band(b, 0.5)
        self.assertGreaterEqual(len(areas), 4)
        for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
            self.assertTrue(all(z.IsOnLayer(layer) and z.GetIsRuleArea() and z.GetDoNotAllowTracks() and z.GetDoNotAllowVias()
                                for z in areas))
        for x, y in ((0.2, 15), (39.8, 15), (20, 0.2), (20, 29.8)):
            p = pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
            self.assertTrue(any(z.Outline().Contains(p) for z in areas), (x, y))
        self.assertFalse(any(z.Outline().Contains(pcbnew.VECTOR2I(pcbnew.FromMM(20), pcbnew.FromMM(15))) for z in areas))

    def test_missing_freerouting_is_one_line_and_exit_2(self):
        """Review Focus 3."""
        with mock.patch("shutil.which", return_value=None), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(autoroute.main([]), 2)
        self.assertEqual(out.getvalue().strip(), "Freerouting not found: install it or put it on the PATH")


if __name__ == "__main__":
    unittest.main()
