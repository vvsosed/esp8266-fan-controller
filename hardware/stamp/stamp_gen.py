"""Generate the home-made board's KiCad project, fan_controller_stamp, into this directory.

The circuit is stamp_netlist's, the geometry stamp_layout's; the factory generator's modules do the writing.
The library tables list two libraries: the factory's project library in hardware/kicad, and this board's
own `stamp` library here.
"""
import argparse
import shutil
import sys
from pathlib import Path

import factory
import relief
import rules
import stamp_board
import stamp_layout
import stamp_netlist

HERE = Path(__file__).resolve().parent
NAME = stamp_layout.NAME
FILES = (NAME + ".kicad_sch", NAME + ".kicad_pcb", NAME + ".kicad_pro")
STAMP_LIB = '\t(lib (name "stamp") (type "KiCad") (uri "{uri}") (options "") (descr "{descr}"))\n'


def write_project(out):
    """The .kicad_pro with this board's rules, and library tables that find both libraries: relative from
    here, absolute from anywhere else (a test's temporary directory)."""
    out = Path(out)
    here = out.resolve() == HERE
    factory.project.write_project(out, NAME, rules=stamp_layout.RULES, track_widths=stamp_layout.TRACK_WIDTHS,
                                  severities=stamp_layout.SEVERITIES,
                                  lib_uri="${KIPRJMOD}/../kicad" if here else str(factory.KICAD_DIR))
    base = "${KIPRJMOD}" if here else str(HERE)
    for kind, path, descr in (("sym", factory.schematic.LIBRARIES["stamp"], "ESP-12F without its flash pins"),
                              ("fp", factory.board.LIBRARIES["stamp"], "ESP-12F without its flash pads")):
        table = out / f"{kind}-lib-table"
        text = table.read_text(encoding="utf-8")
        end = text.rindex(")")                                 # the table's own closing parenthesis
        table.write_text(text[:end] + STAMP_LIB.format(uri=f"{base}/{path.name}", descr=descr) + text[end:], encoding="utf-8")


def write_schematic(out):
    return factory.gen.write_schematic(Path(out) / FILES[0], parts=stamp_netlist.PARTS, lay=stamp_layout)


def write_board(out):
    path = Path(out) / FILES[1]
    factory.board.save(stamp_board.build(), path)
    return path


def write_files(out):
    """The project, the schematic and the board, into `out`."""
    write_project(out)
    write_schematic(out)
    write_board(out)


def drc(out):
    """kicad-cli's rule check of the board in `out`, at every severity, with the schematic parity."""
    return factory.board.drc(Path(out) / FILES[1], "all")


def check(out):
    """ERC errors, the sheet's nets against the stamp netlist, DRC errors, open connections and schematic parity, then
    rules.check on the board built in memory: a reloaded file has its back-only pads on the front again. Writes
    out/out/erc.txt and out/out/drc.txt (every severity, to read); returns the problems, empty when all is clean."""
    out = Path(out)
    o = out / "out"
    o.mkdir(exist_ok=True)
    sch, pcb = out / FILES[0], out / FILES[1]
    problems = factory.gen.check_schematic(sch, stamp_netlist.NETS)
    rep = drc(out)
    problems += factory.gen.drc_problems(rep)
    problems += rules.check(stamp_board.build(), stamp_layout)
    factory.gen.write_reports(o, sch, pcb, date=stamp_layout.TITLE["date"])
    return problems


def main(argv):
    """Writes out/copper.scad here, and with --stl both stamp models into out/stl/ (about 10 s a side: OpenSCAD 2021
    renders with CGAL). OpenSCAD is looked for before anything else: without it, one line and exit 2."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--quick", action="store_true", help="skip the slow exports (none yet)")
    ap.add_argument("--stl", action="store_true", help="also build the two stamp models (needs OpenSCAD)")
    args = ap.parse_args(argv)
    if args.stl and shutil.which("openscad") is None:
        print(relief.NOT_FOUND)
        return 2
    print(relief.write(stamp_board.build(), HERE))
    if args.stl:
        for side in relief.SIDES:
            print(relief.stl(HERE, side))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
