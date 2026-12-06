import pathlib
import re
import sys
import types
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import factory              # noqa: E402,F401  (first: puts hardware/kicad on the path)
import buildsheet           # noqa: E402
import pcbnew               # noqa: E402
import rules                # noqa: E402
import stamp_board          # noqa: E402
import stamp_layout         # noqa: E402

RES = "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal"


def mm(x, y):
    return pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))


def one_resistor():
    """An empty board with R1 at (50, 50) and net A on its pad 1."""
    b = pcbnew.CreateEmptyBoard()
    b.Add(pcbnew.NETINFO_ITEM(b, "A"))
    fp = factory.board.load_footprint(RES)
    fp.SetReference("R1")
    fp.SetPosition(mm(50, 50))
    b.Add(fp)
    fp.Pads()[0].SetNet(b.FindNet("A"))
    return b


def track(b, layer, a, c):
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(mm(*a))
    t.SetEnd(mm(*c))
    t.SetWidth(pcbnew.FromMM(2.0))
    t.SetLayer(layer)
    t.SetNet(b.FindNet("A"))
    b.Add(t)


class BuildSheetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = stamp_board.build()
        cls.s = buildsheet.text(cls.b, stamp_layout)

    def test_a_front_track_ending_off_centre_still_counts(self):
        """Review Focus 4. A resistor, a front track ending 0.5 mm from pad 1's centre, a back track on pad 2."""
        b = one_resistor()
        track(b, pcbnew.F_Cu, (50.5, 50.0), (50.5, 40.0))
        track(b, pcbnew.B_Cu, (57.62, 50.0), (57.62, 40.0))
        self.assertEqual(buildsheet.both_sides(b), [("R1.1", "A")])

    def test_a_front_track_beside_the_pad_does_not_count(self):
        b = one_resistor()
        track(b, pcbnew.F_Cu, (54.0, 50.0), (54.0, 40.0))
        self.assertEqual(buildsheet.both_sides(b), [])

    def test_text_lists_every_link_leg_and_drill(self):
        s, b = self.s, self.b
        self.assertTrue(s.startswith("ESP8266 fan controller, home-made board\nBoard: 100.0 x 70.0 mm, two-sided\n"))
        n = rules.links(b, stamp_layout)[1]
        self.assertIn(f"Wire links: {n} ", s)
        self.assertEqual(len(re.findall(r"^  \( *[\d.]+, *[\d.]+\)  \S+$", s, re.M)), n)
        legs = buildsheet.both_sides(b)
        self.assertIn(f"Solder on both sides: {len(legs)} legs", s)
        for ref_pad, net in legs:
            self.assertRegex(s, rf"(?m)^  {re.escape(ref_pad)} +{re.escape(net)}$")
        self.assertRegex(s, r"(?m)^  3\.2 mm  x 4$")                       # the mounting holes
        self.assertEqual(s, buildsheet.text(stamp_board.build(), stamp_layout))

    def test_the_three_off_centre_legs_are_listed(self):
        legs = dict(buildsheet.both_sides(self.b))
        for ref_pad in ("R1.2", "R6.1", "R8.1"):
            self.assertIn(ref_pad, legs)

    def test_connectors_list_every_pin(self):
        fps = self.b.GetFootprints()
        refs = []
        for i in range(len(fps)):
            ref = fps[i].GetReference()
            if not ref.startswith("J"):
                continue
            refs.append(ref)
            line = next(l for l in self.s.splitlines() if l.startswith(f"  {ref}  "))
            for p in fps[i].Pads():
                x, y = pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)
                self.assertIn(f"{p.GetNumber()} {p.GetNetname()} ({x:5.1f}, {y:5.1f})", line)
        self.assertEqual(len(refs), 8)
        self.assertIn("\nConnectors: pin 1 first, as seen from the front\n", self.s)
        self.assertEqual(re.findall(r"(?m)^  (J\d)  ", self.s), sorted(refs))

    def test_fan_header_wall_sides(self):
        """J4 is unrotated: the Molex KK footprint draws its lock wall (the two long lines) on its +y side, the bottom
        edge. J3 and J5 are turned 180 degrees, so theirs faces the top edge. The other headers have no wall."""
        lines = {l.split()[0]: l for l in self.s.splitlines() if re.match(r"  J\d  ", l)}
        self.assertTrue(lines["J4"].endswith("lock wall toward the bottom edge"), lines["J4"])
        self.assertTrue(lines["J3"].endswith("lock wall toward the top edge"), lines["J3"])
        self.assertTrue(lines["J5"].endswith("lock wall toward the top edge"), lines["J5"])
        for ref in ("J1", "J2", "J6", "J7", "J8"):
            self.assertNotIn("lock wall", lines[ref])

    def test_insulate_section_names_u2_and_ground(self):
        self.assertIn("\nMount raised or insulate (bare front copper under the body)\n  U2  ", self.s)
        line = next(l for l in self.s.splitlines() if l.startswith("  U2  "))
        self.assertIn("GND", line)

    def test_insulate_section_left_out_when_nothing_crosses(self):
        lay = types.SimpleNamespace(**{k: v for k, v in vars(stamp_layout).items() if k.isupper()})
        lay.INSULATE = ()
        self.assertNotIn("Mount raised", buildsheet.text(self.b, lay))

    def test_ends_with_the_necks_line(self):
        self.assertRegex(self.s.rstrip().splitlines()[-1],
                         r"^Necks: longest [\d.]+ mm, [\d.]+ mm of track under 2\.0 mm in all$")


if __name__ == "__main__":
    unittest.main()
