import contextlib
import io
import pathlib
import re
import sys
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import factory              # noqa: F401  (first)
import pcbnew

import stamp_board
import stamp_gen
import stamp_layout
import toner


def black(content, x, y):
    """Whether the sheet's copper covers (x, y), by the even-odd rule over each filled path, read as a PDF reader does:
    `h` leaves the pen at the subpath's start, so a chain without its own `m` would carry on from there."""
    for line in (l for l in content.splitlines() if l.endswith(" f*")):
        edges, start, pen = [], None, None
        for px, py, op in re.findall(r"(?:(-?[\d.]+) (-?[\d.]+) )?([mlh])\b", line):
            if op == "h":
                edges.append((pen, start))
                pen = start
                continue
            p = (float(px), float(py))
            if op == "l":
                edges.append((pen, p))
            else:
                start = p
            pen = p
        hits = sum((y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1) for (x1, y1), (x2, y2) in edges)
        if hits % 2:
            return True
    return False


class TonerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board = stamp_board.build()
        cls.sheet = {side: toner.content(cls.board, side) for side in ("front", "back")}

    def test_front_is_mirrored_and_back_is_not(self):
        """The middle of every track is black where the face puts it, and some would be bare the other way round."""
        w, h = stamp_layout.BOARD
        for side, layer in (("front", pcbnew.F_Cu), ("back", pcbnew.B_Cu)):
            tracks = [self.board.Tracks()[i].Cast() for i in range(len(self.board.Tracks()))]
            mids = [((pcbnew.ToMM(t.GetStart().x + t.GetEnd().x) / 2), pcbnew.ToMM(t.GetStart().y + t.GetEnd().y) / 2)
                    for t in tracks if t.GetClass() != "PCB_VIA" and t.IsOnLayer(layer)]
            self.assertGreater(len(mids), 10)
            right = [black(self.sheet[side], w - x if side == "front" else x, h - y) for x, y in mids]
            wrong = [black(self.sheet[side], x if side == "front" else w - x, h - y) for x, y in mids]
            self.assertTrue(all(right), side)
            self.assertFalse(all(wrong), side)

    def test_closed_ring_stays_whole(self):
        b = pcbnew.BOARD()
        pts = [(20, 20), (60, 20), (60, 50), (20, 50)]
        for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pcbnew.VECTOR2I_MM(x1, y1))
            t.SetEnd(pcbnew.VECTOR2I_MM(x2, y2))
            t.SetWidth(pcbnew.FromMM(2))
            t.SetLayer(pcbnew.B_Cu)
            b.Add(t)
        sheet, h = toner.content(b, "back"), stamp_layout.BOARD[1]
        for k in range(20, 61):
            for d in (-0.8, 0, 0.8):
                self.assertTrue(black(sheet, k, h - 20 + d) and black(sheet, k, h - 50 + d), k)
        for k in range(20, 51):
            for d in (-0.8, 0, 0.8):
                self.assertTrue(black(sheet, 20 + d, h - k) and black(sheet, 60 + d, h - k), k)
        for x in range(22, 59):
            for y in range(22, 49):
                self.assertFalse(black(sheet, x, h - y), (x, y))

    def test_pdf_is_a4_and_repeatable(self):
        data = toner.pdf(self.board, "front")
        self.assertEqual(data, toner.pdf(self.board, "front"))
        self.assertIn(b"/MediaBox [0 0 595.2756 841.8898]", data)
        self.assertTrue(self.sheet["front"].startswith("2.83464567 0 0 2.83464567 "))          # 1 mm = 72 / 25.4 pt
        start = int(data.rsplit(b"startxref\n", 1)[1].split()[0])
        self.assertTrue(data[start:].startswith(b"xref"))

    def test_failed_checks_leave_no_sheets(self):
        out = pathlib.Path(tempfile.mkdtemp())
        old = out / "out" / "toner" / "front.pdf"
        old.parent.mkdir(parents=True)
        old.write_text("old")
        with mock.patch("toner.checked", return_value=["open: A <-> B"]), contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(toner.main(out), 1)
        self.assertFalse(old.exists())
        self.assertIn("open: A <-> B", said.getvalue())

    def test_a_short_is_found(self):
        """checked() looks at the layout itself: a front track laid across others is reported."""
        with mock.patch.object(stamp_layout, "ROUTES", stamp_layout.ROUTES + [("GND", "F.Cu", [(5, 35), (95, 35)])]):
            self.assertTrue(toner.checked())

    def test_regenerating_deletes_old_models_and_sheets(self):
        out = pathlib.Path(tempfile.mkdtemp())
        old = [out / "out" / "stl" / "stamp-front.stl", out / "out" / "toner" / "front.pdf"]
        for f in old:
            f.parent.mkdir(parents=True)
            f.write_text("old")
        with mock.patch("stamp_gen.write_files"), mock.patch("stamp_gen.check", return_value=["a problem"]):
            stamp_gen.write_all(out, quick=True)
        self.assertEqual([f for f in old if f.exists()], [])


if __name__ == "__main__":
    unittest.main()
