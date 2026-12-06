"""Generate the home-made board's KiCad project, fan_controller_stamp, into this directory.

The circuit is stamp_netlist's, the geometry stamp_layout's; the factory generator's modules do the writing.
The library tables list two libraries: the factory's project library in hardware/kicad, and this board's
own `stamp` library here.
"""
from pathlib import Path

import factory
import rules
import stamp_board
import stamp_layout
import stamp_netlist

HERE = Path(__file__).resolve().parent
NAME = "fan_controller_stamp"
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
    problems += [f"DRC {v['type']}: {v['description']} at {v['items'][0]['pos']}" for v in rep["violations"] if v["severity"] == "error"]
    problems += ["open: " + " <-> ".join(i["description"] for i in v["items"]) for v in rep["unconnected_items"]]
    problems += [f"parity {v['type']}: {v['description']}" for v in rep["schematic_parity"]]
    problems += rules.check(stamp_board.build(), stamp_layout)
    factory.gen._cli("sch", "erc", "--format", "report", "--severity-all", "-o", o / "erc.txt", sch)
    factory.gen._cli("pcb", "drc", "--format", "report", "--schematic-parity", "--refill-zones", "--severity-all", "-o", o / "drc.txt", pcb)
    for name in ("erc.txt", "drc.txt"):
        factory.gen._undate(o / name, date=stamp_layout.TITLE["date"])
    return problems
