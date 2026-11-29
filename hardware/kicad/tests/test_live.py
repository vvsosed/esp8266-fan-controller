import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0]))
import live


class LiveTest(unittest.TestCase):
    def test_entry_is_a_pcb_parts_line(self):
        """What the editor reports comes back as a line to paste into layout.PCB_PARTS: millimetres, KiCad's
        counter-clockwise angle folded into 0..359 as the table writes it."""
        self.assertEqual(live.entry("D2", 15680000, 26050000, 180.0), '    "D2": (15.68, 26.05, 180),')
        self.assertEqual(live.entry("R7", 51300000, 10000000, -90.0), '    "R7": (51.3, 10.0, 270),')
        self.assertEqual(live.entry("J2", 5400000, 11000000, 0.0), '    "J2": (5.4, 11.0, 0),')
        self.assertEqual(live.entry("Q3", 56000000, 35500000, 22.5), '    "Q3": (56.0, 35.5, 22.5),')


if __name__ == "__main__":
    unittest.main()
