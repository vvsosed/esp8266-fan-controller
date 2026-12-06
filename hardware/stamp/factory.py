"""The factory board's generator modules (hardware/kicad), imported once for the home-made board.

hardware/kicad goes on sys.path, so its module names (board, gen, layout, netlist, project, schematic,
ids, sexp, live, diffout) are taken: no module in this directory may use one of them.

This board's own library, nickname `stamp`, holds the module without its flash pins (make_module.py).
It is kept apart from the factory's: pcbnew reads a whole footprint folder on every load, drawing
identifiers for each footprint in it, so one more file there would change the factory board.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
KICAD_DIR = HERE.parent / "kicad"
if str(KICAD_DIR) not in sys.path:
    sys.path.insert(0, str(KICAD_DIR))

import board        # noqa: E402
import gen          # noqa: E402,F401
import layout       # noqa: E402,F401
import netlist      # noqa: E402,F401
import project      # noqa: E402,F401
import schematic    # noqa: E402

board.LIBRARIES["stamp"] = HERE / "stamp.pretty"
schematic.LIBRARIES["stamp"] = HERE / "stamp.kicad_sym"
