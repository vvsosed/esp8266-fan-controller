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

    def test_a_track_just_outside_the_pad_edge_still_counts(self):
        """KiCad connects it: the 2 mm track's shape overlaps the pad although no end is inside."""
        b = one_resistor()
        r = pcbnew.ToMM(b.FindFootprintByReference("R1").Pads()[0].GetSize().x) / 2
        track(b, pcbnew.F_Cu, (50.0, 50.0 - r - 0.2), (50.0, 40.0))
        self.assertEqual(buildsheet.both_sides(b), [("R1.1", "A")])

    def test_a_track_crossing_the_pad_with_no_end_on_it_counts(self):
        b = one_resistor()
        track(b, pcbnew.F_Cu, (44.0, 50.0), (55.0, 50.0))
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
            self.assertRegex(s, rf"(?m)^  {re.escape(ref_pad)} +\( *[\d.]+, *[\d.]+\)  {re.escape(net)}$")
        self.assertRegex(s, r"(?m)^  3\.2 mm  x 4$")                       # the mounting holes
        self.assertEqual(s, buildsheet.text(stamp_board.build(), stamp_layout))

    def test_positions_are_said_to_be_from_the_corner(self):
        self.assertEqual(self.s.splitlines()[2], "Positions: mm from the board's top-left corner, seen from the front")

    def test_leg_positions_are_the_pads(self):
        for ref_pad, _, (x, y) in buildsheet._legs(self.b):
            ref, num = ref_pad.split(".")
            p = next(p for p in stamp_board.pads(self.b, ref) if p.GetNumber() == num)
            self.assertEqual((x, y), (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)))
            self.assertIn(f"{ref_pad:<6} ({x:5.1f}, {y:5.1f})", self.s)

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

    def test_drill_map_is_one_to_one_with_a_cross_per_hole(self):
        svg = buildsheet.drill_map(self.b, stamp_layout)
        self.assertIn('width="100mm" height="70mm" viewBox="0 0 100 70"', svg)
        holes = buildsheet.holes(self.b)
        self.assertEqual(len(re.findall(r'class="cross"', svg)), len(holes))
        self.assertEqual(len(re.findall(r'class="hole"', svg)), len(holes))
        self.assertEqual(len(holes), sum(int(n) for n in re.findall(r"(?m)^  [\d. x]+ mm  x (\d+)$", self.s)))
        for x, y in ((61.5, 2.3), (64.5, 5.6)):                                       # the wire links
            self.assertIn(f'<path class="cross" d="M{x - 0.9:g} {y:g}H{x + 0.9:g}M{x:g} {y - 0.9:g}V{y + 0.9:g}"/>', svg)
        m = re.search(r'M([\d.]+) ([\d.]+)V[\d.]+H([\d.]+)V', svg.split("</g>", 1)[1])
        self.assertAlmostEqual(float(m.group(3)) - float(m.group(1)), 50.0)           # the scale bar, 50 mm

    def test_drill_map_legend_and_scale_bar_keep_clear_of_holes(self):
        lx, ly = buildsheet.LEGEND_AT
        sx, sy = buildsheet.SCALE_AT
        rows = len({s for _, _, s in buildsheet.holes(self.b)})
        ax, ay = buildsheet.SIDE_AT
        h = buildsheet.SIDE_HALF
        boxes = [(lx - 1, ly - 2.5, lx + 20, ly + 3.0 * rows + 1.6),       # the last sample circle is 3.2 mm wide
                 (sx - 1, sy - 3.4, sx + 51, sy + 1), (ax - h, ay - 2.5, ax + h, ay + 1)]
        self.assertLessEqual(sx + 51, 100)
        for x, y, size in buildsheet.holes(self.b):
            r = max(size) / 2 + 0.5
            for x0, y0, x1, y1 in boxes:
                self.assertFalse(x0 - r < x < x1 + r and y0 - r < y < y1 + r, (x, y, size))

    def test_drill_map_says_it_is_the_front_view(self):
        """The mounting holes are mirror-symmetric, so a print taped to the back would otherwise look right."""
        svg = buildsheet.drill_map(self.b, stamp_layout)
        self.assertRegex(svg, r"<text [^>]*>FRONT[^<]*</text>")

    def test_the_sheet_names_the_minis_input_at_the_12v_pad(self):
        """No silkscreen: a Mini-360 turned round puts its ground on +12 V and on the 3.3 V rail."""
        pad = self.b.FindFootprintByReference("U2").FindPadByNumber("1")
        x, y = pcbnew.ToMM(pad.GetPosition().x), pcbnew.ToMM(pad.GetPosition().y)
        self.assertIn(f"IN+ +12V ({x:5.1f}, {y:5.1f})", self.s)
        self.assertRegex(self.s, r"Mini-360 \(U2\): input end toward the (top|bottom|left|right) edge")
        # the edge follows the pads: IN+ (pin 1) lies below OUT+ (pin 3) on this board
        out_y = pcbnew.ToMM(self.b.FindFootprintByReference("U2").FindPadByNumber("3").GetPosition().y)
        self.assertIn("input end toward the " + ("bottom" if y > out_y else "top") + " edge", self.s)


if __name__ == "__main__":
    unittest.main()
