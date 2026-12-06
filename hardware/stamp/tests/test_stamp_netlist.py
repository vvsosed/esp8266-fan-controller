import pathlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import factory              # noqa: E402  (first: puts hardware/kicad on the path)
import make_module          # noqa: E402
import stamp_gen            # noqa: E402
import stamp_netlist        # noqa: E402
from sexp import find, find_all, parse   # noqa: E402


class NetlistTest(unittest.TestCase):
    maxDiff = None                  # the library copies are compared as whole files: CI needs the full diff
    def test_same_circuit_but_plain_holes_and_no_flash_pins(self):
        f = factory.netlist
        self.assertEqual(set(stamp_netlist.PARTS), set(f.PARTS))
        for ref, p in f.PARTS.items():
            q = stamp_netlist.PARTS[ref]
            if ref[0] == "H":
                self.assertEqual((q.footprint, q.pins), ("MountingHole:MountingHole_3.2mm_M3", {}))
            elif ref == "U1":
                self.assertEqual(q.footprint, "stamp:ESP-12F_sides")
                self.assertEqual(q.pins, {k: v for k, v in p.pins.items() if k not in make_module.FLASH})
            else:
                self.assertEqual(q, p)
        self.assertEqual(stamp_netlist.NETS, {n: {rp for rp in pins if rp[0][0] != "H"} for n, pins in f.NETS.items()})

    def test_module_without_flash_pins_matches_the_stock_one(self):
        sch = factory.schematic
        stock = sch.pin_offsets(sch.load_symbol("RF_Module:ESP-12F"))
        ours = sch.pin_offsets(sch.load_symbol("stamp:ESP-12F_sides"))
        self.assertEqual(ours, {k: v for k, v in stock.items() if k not in make_module.FLASH})
        a, b = factory.board.load_footprint("RF_Module:ESP-12E"), factory.board.load_footprint("stamp:ESP-12F_sides")
        pos = lambda fp: {fp.Pads()[i].GetNumber(): (fp.Pads()[i].GetPosition().x, fp.Pads()[i].GetPosition().y) for i in range(len(fp.Pads()))}
        self.assertEqual(pos(b), {k: v for k, v in pos(a).items() if k not in make_module.FLASH})

    def test_library_copies_are_current(self):
        lib = HERE.parent
        self.assertEqual((lib / "stamp.pretty" / "ESP-12F_sides.kicad_mod").read_text(), make_module.footprint())
        self.assertIn(make_module.symbol(), (lib / "stamp.kicad_sym").read_text())

    def test_schematic_is_clean_and_has_the_nets(self):
        out = Path(tempfile.mkdtemp())
        stamp_gen.write_project(out)
        sch = stamp_gen.write_schematic(out)
        self.assertEqual(sch.name, "fan_controller_stamp.kicad_sch")
        self.assertEqual(factory.gen.check_schematic(sch, nets=stamp_netlist.NETS), [])

    def test_library_tables_list_both_libraries(self):
        """Relative paths in the project's own folder, absolute ones anywhere else."""
        for home in (False, True):
            out = Path(tempfile.mkdtemp()).resolve()
            with mock.patch.object(stamp_gen, "HERE", out if home else stamp_gen.HERE):
                stamp_gen.write_project(out)
            kicad, stamp = ("${KIPRJMOD}/../kicad", "${KIPRJMOD}") if home else (str(factory.KICAD_DIR), str(HERE.parent))
            for table, ext in (("sym-lib-table", "kicad_sym"), ("fp-lib-table", "pretty")):
                libs = {find(l, "name")[1]: find(l, "uri")[1] for l in find_all(parse((out / table).read_text()), "lib")}
                self.assertEqual(libs, {"fan_controller": f"{kicad}/fan_controller.{ext}", "stamp": f"{stamp}/stamp.{ext}"})


if __name__ == "__main__":
    unittest.main()
