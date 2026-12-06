import pathlib
import sys
import types
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import factory              # noqa: E402,F401  (first: puts hardware/kicad on the path)
import pcbnew               # noqa: E402
import rules                # noqa: E402

LAY = types.SimpleNamespace(TRACK=2.0, MIN_FEATURE=1.0, VIA=(2.5, 0.8), NECK_MAX=15.0, LINK_CEILING=2, BACK_ONLY=(),
                            HOLES={}, HOLE_CLEAR=3.5)
ESP = "stamp:ESP-12F_sides"
RES = "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal"


def board(footprint, ref, at, net_pad=None):
    """An empty board with one footprint at `at` (mm), and net N on pad `net_pad`."""
    b = pcbnew.CreateEmptyBoard()
    b.Add(pcbnew.NETINFO_ITEM(b, "N"))
    fp = factory.board.load_footprint(footprint)
    fp.SetReference(ref)
    fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(at[0]), pcbnew.FromMM(at[1])))
    b.Add(fp)
    for p in fp.Pads():
        if p.GetNumber() == net_pad:
            p.SetNet(b.FindNet("N"))
    return b, fp


def track(b, net, layer, a, c, width):
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(a[0]), pcbnew.FromMM(a[1])))
    t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(c[0]), pcbnew.FromMM(c[1])))
    t.SetWidth(pcbnew.FromMM(width))
    t.SetLayer(layer)
    t.SetNet(b.FindNet(net))
    b.Add(t)


def via(b, at, size=2.5, drill=0.8):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(at[0]), pcbnew.FromMM(at[1])))
    v.SetWidth(pcbnew.FromMM(size))
    v.SetDrill(pcbnew.FromMM(drill))
    v.SetNet(b.FindNet("N"))
    b.Add(v)


def pad_at(fp, number):
    p = next(p for p in fp.Pads() if p.GetNumber() == number)
    return pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)


def esp_board():
    b, fp = board(ESP, "U1", (50, 5), "1")
    x, y = pad_at(fp, "1")
    return b, x, y


F = pcbnew.F_Cu


class RulesTest(unittest.TestCase):
    def test_neck_from_a_narrow_pad_is_legal(self):
        b, x, y = esp_board()
        track(b, "N", F, (x, y), (x + 14, y), 1.0)
        track(b, "N", F, (x + 14, y), (x + 30, y), 2.0)
        problems, stats = rules.necks(b, LAY)
        self.assertEqual(problems, [])
        self.assertAlmostEqual(stats["longest"], 14.0, places=2)
        self.assertAlmostEqual(stats["total"], 14.0, places=2)

    def test_neck_too_long(self):
        b, x, y = esp_board()
        track(b, "N", F, (x, y), (x + 16, y), 1.0)
        track(b, "N", F, (x + 16, y), (x + 30, y), 2.0)
        problems = rules.necks(b, LAY)[0]
        self.assertEqual(len(problems), 1)
        self.assertIn("16.0", problems[0])

    def test_thin_track_that_reaches_no_narrow_pad(self):
        b, x, y = esp_board()
        track(b, "N", F, (x, y), (x + 5, y), 2.0)
        track(b, "N", F, (x + 5, y), (x + 10, y), 1.5)
        track(b, "N", F, (x + 10, y), (x + 15, y), 2.0)
        self.assertEqual(len(rules.necks(b, LAY)[0]), 1)

    def test_neck_thinner_than_its_pad(self):
        b, fp = board(RES, "R1", (50, 20), "1")
        x, y = pad_at(fp, "1")
        track(b, "N", F, (x, y), (x + 5, y), 1.0)
        track(b, "N", F, (x + 5, y), (x + 15, y), 2.0)
        self.assertEqual(len(rules.necks(b, LAY)[0]), 1)

    def test_neck_may_widen_in_steps(self):
        b, x, y = esp_board()
        track(b, "N", F, (x, y), (x + 5, y), 1.0)
        track(b, "N", F, (x + 5, y), (x + 10, y), 1.5)
        track(b, "N", F, (x + 10, y), (x + 20, y), 2.0)
        problems, stats = rules.necks(b, LAY)
        self.assertEqual(problems, [])
        self.assertAlmostEqual(stats["longest"], 10.0, places=2)

    def test_features(self):
        thin, x, y = esp_board()
        track(thin, "N", F, (x, y), (x + 5, y), 0.9)
        self.assertEqual(len(rules.features(thin, LAY)), 1)
        small, x, y = esp_board()
        via(small, (x, y + 10), 2.0, 0.8)
        self.assertEqual(len(rules.features(small, LAY)), 1)
        clean, x, y = esp_board()
        via(clean, (x, y + 10))
        track(clean, "N", F, (x, y), (x + 5, y), 1.0)
        self.assertEqual(rules.features(clean, LAY), [])

    def test_links_are_counted_and_capped(self):
        b, x, y = esp_board()
        for k in range(3):
            via(b, (x, y + 10 + 4 * k))
        problems, n = rules.links(b, LAY)
        self.assertEqual((len(problems), n), (1, 3))
        self.assertEqual(rules.links(b, types.SimpleNamespace(**{**vars(LAY), "LINK_CEILING": None}))[0], [])

    def test_back_only_pad_on_the_front(self):
        b, _ = board(RES, "R1", (50, 20), "1")
        lay = types.SimpleNamespace(**{**vars(LAY), "BACK_ONLY": ("R1.1",)})
        self.assertEqual(len(rules.back_only(b, lay)), 1)
        self.assertEqual(rules.back_only(b, LAY), [])

    def test_copper_near_a_mounting_hole(self):
        lay = types.SimpleNamespace(**{**vars(LAY), "HOLES": {"H1": (10.0, 10.0)}})
        for gap, count in ((3.0, 1), (6.0, 0)):               # nearest pad edge's distance from the hole's centre
            b, _ = board(RES, "R1", (10.0 + gap + 0.8, 10.0), "1")
            self.assertEqual(len(rules.holes(b, lay)), count, gap)


if __name__ == "__main__":
    unittest.main()
