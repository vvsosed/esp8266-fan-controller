"""The ESP-12F without its flash pins 9 to 14, as `stamp:ESP-12F_sides`, for the home-made board.

The six pads on the module's bottom edge are its own flash, unused here. At the corners they sit 0.86 mm
from the side pads, and stamped ink bridging two of them would short the flash, so they get no copper.
A pad with no copper loses its number when pcbnew saves the board, and the parity check then misses the
symbol's pin: so the symbol loses the six pins too. Both are derived from the stock libraries:

    python3 make_module.py      # rewrites stamp.kicad_sym and stamp.pretty/ESP-12F_sides.kicad_mod
"""
import factory
from sexp import Sym, dump, find, find_all, parse

FLASH = ("9", "10", "11", "12", "13", "14")
NAME = "ESP-12F_sides"
STOCK_SYM = factory.schematic.SYMBOL_DIR / "RF_Module.kicad_sym"
STOCK_FP = factory.board.FOOTPRINT_DIR / "RF_Module.pretty" / "ESP-12E.kicad_mod"
SYM_LIB = factory.schematic.LIBRARIES["stamp"]
FP_FILE = factory.board.LIBRARIES["stamp"] / f"{NAME}.kicad_mod"


def _is(node, head):
    return isinstance(node, list) and bool(node) and node[0] == Sym(head)


def _symbol():
    node = factory.schematic.load_symbol("RF_Module:ESP-12F")         # a fresh copy, sub-units named ESP-12F_*
    node[1] = NAME
    for p in find_all(node, "property"):
        if p[1] == "Footprint":
            p[2] = f"stamp:{NAME}"
    for u in find_all(node, "symbol"):
        u[1] = NAME + u[1][len("ESP-12F"):]
        u[:] = [x for x in u if not (_is(x, "pin") and find(x, "number")[1] in FLASH)]
    return node


def symbol():
    """The stock ESP-12F, flattened (it extends the ESP-12E), less the flash pins; as it sits in the library."""
    return dump(_symbol(), 1)


def footprint():
    """The stock ESP-12E footprint, less the flash pads, renamed; the whole file."""
    node = parse(STOCK_FP.read_text(encoding="utf-8"))
    node[1] = NAME
    node[:] = [x for x in node if not (_is(x, "pad") and x[1] in FLASH)]
    return dump(node) + "\n"


def library():
    """The symbol library: this one symbol, in the stock library's file version."""
    version = find(parse(STOCK_SYM.read_text(encoding="utf-8")), "version")
    return dump([Sym("kicad_symbol_lib"), version, [Sym("generator"), "fan_controller_gen"],
                 [Sym("generator_version"), "1.0"], _symbol()]) + "\n"


def main():
    FP_FILE.parent.mkdir(exist_ok=True)
    FP_FILE.write_text(footprint(), encoding="utf-8")
    SYM_LIB.write_text(library(), encoding="utf-8")
    print(f"{FP_FILE.parent.name}/{FP_FILE.name} and {SYM_LIB.name} written")


if __name__ == "__main__":
    main()
