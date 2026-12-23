"""Generate the home-made board's KiCad project, fan_controller_stamp, into this directory.

The circuit is stamp_netlist's, the geometry stamp_layout's; the factory generator's modules do the writing.
The library tables list two libraries: the factory's project library in hardware/kicad, and this board's
own `stamp` library here.
"""
import argparse
import shutil
import sys
import tempfile
from pathlib import Path

import buildsheet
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


def export(out):
    """out/out/: the build sheet, copper.scad, the assembly drawing (F.Fab, Edge.Cuts) and the drill file and its 1:1 map (drawn here: kicad-cli fits its map to A4).
    The board is built in memory for the sheet and the scad, since a reloaded file has its back-only pads on the front
    again; the saved file serves the exports that do not depend on copper layers. No copper plot: it would show that
    wrong copper."""
    out = Path(out)
    o = out / "out"
    o.mkdir(exist_ok=True)
    pcb = out / FILES[1]
    b = stamp_board.build()
    (o / "build.txt").write_text(buildsheet.text(b, stamp_layout), encoding="utf-8")
    relief.write(b, out)
    gen = factory.gen
    gen._cli("pcb", "export", "svg", "--layers", "F.Fab,Edge.Cuts", "--page-size-mode", "2", "--exclude-drawing-sheet",
             "--drill-shape-opt", "0",
             "-o", o / "assembly.svg", pcb)
    with tempfile.TemporaryDirectory() as d:                   # kicad-cli names the drill file after the board
        gen._cli("pcb", "export", "drill", "-o", d + "/", "--format", "excellon", "--excellon-units", "mm",
                 pcb)
        shutil.move(next(Path(d).glob("*.drl")), o / "drill.drl")
    (o / "drill-map.svg").write_text(buildsheet.drill_map(b, stamp_layout), encoding="utf-8")
    for name in ("assembly.svg", "drill.drl"):
        gen._undate(o / name, stamp_layout.TITLE["date"])


def write_all(out=HERE, quick=False):
    """The project files, then the checks and, unless quick, the exports. Returns the problems (empty = clean). First
    deletes the stamp models and toner sheets, which are git-ignored: left over from another layout, nothing would show
    that they don't match the board."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for made in ("stl", "toner"):
        shutil.rmtree(out / "out" / made, ignore_errors=True)
    write_files(out)
    problems = check(out)
    if not quick:
        export(out)
    return problems


def main(argv):
    """Writes the project, runs the checks and exports the build sheet, drawing and drill files into out/; with --stl
    also both stamp models into out/stl/ (about 10 s a side: OpenSCAD 2021 renders with CGAL). OpenSCAD is looked for
    before anything else: without it, one line and exit 2."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--quick", action="store_true", help="skip the exports")
    ap.add_argument("--stl", action="store_true", help="also build the two stamp models (needs OpenSCAD)")
    args = ap.parse_args(argv)
    if args.stl and shutil.which("openscad") is None:
        print(relief.NOT_FOUND)
        return 2
    problems = write_all(HERE, args.quick)
    for p in problems:
        print(p)
    state = "clean" if not problems else f"{len(problems)} problem{'s' if len(problems) > 1 else ''}"
    print(f"{len(stamp_netlist.PARTS)} parts, {len(stamp_netlist.NETS)} nets: {state}" + ("" if args.quick else "; files in out/"))
    if args.stl and problems:
        print("The board failed its checks: no stamp models built")
    elif args.stl:
        relief.write(stamp_board.build(), HERE)                # the models read copper.scad, which --quick skips
        for side in relief.SIDES:
            print(relief.stl(HERE, side))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
