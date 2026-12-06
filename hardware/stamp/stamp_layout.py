"""Where everything sits on the home-made board, and the rules its copper keeps. The only place its geometry lives.

Millimetres, origin at the board's top-left corner, y down, as in hardware/kicad/layout.py. The schematic
is the factory's sheet, less the mounting holes' ground wiring: the holes here are plain.
"""
import routes_auto
from factory import layout as _factory

# the board, its holes, and the rules its copper keeps
BOARD = (100.0, 70.0)
HOLES = {"H1": (4.0, 4.0), "H2": (96.0, 4.0), "H3": (4.0, 66.0), "H4": (96.0, 66.0)}
GAP, TRACK, MIN_FEATURE = 1.0, 2.0, 1.0
VIA = (2.5, 0.8)                 # a wire link: pad, hole
NECK_MAX = 15.0                  # mm of track under TRACK, measured from the pad's centre
LINK_CEILING = None              # most wire links the board may have; None = no limit yet
HOLE_CLEAR = 3.5                 # no copper this close to a mounting hole's centre
PAD_LONG = 2.4                   # a narrowed pad is at least this long the other way
ROW_HOLE = {"J3": 1.0, "J4": 1.0, "J5": 1.0}      # 0.64 mm square pins: the 1.19 mm library hole shrinks
BACK_ONLY = ("J1", "J2", "J3", "J4", "J5", "J6", "J7", "J8", "SW1", "SW2", "U2", "D2.1", "R3.1")
RULES = dict(clearance=1.0, track=2.0, via=2.5, drill=0.8, edge=1.0, min_track=1.0, hole=1.0)
TRACK_WIDTHS = [1.0, 1.5, 2.0]
SEVERITIES = {"lib_footprint_mismatch": "ignore"}
TRACK_WIDTH, WIDTH, ZONES, SILK, WIDE_SPOKES = 2.0, {}, False, [], ()
REF_AT = {ref: "hide" for ref in HOLES}
TITLE = {"title": "ESP8266 fan controller, home-made board", "rev": "1.0", "date": "2026-12-05", "company": "",
         "comment1": "https://github.com/vvsosed/esp8266-fan-controller"}

# ---------------------------------------------------------------- schematic
# The factory's sheet. A plain hole has no pin, so the holes' ground wires and junctions go, and one wire
# keeps the GND symbol on the power flag that drives the net.
G = _factory.G
SCH_PARTS, SCH_LABELS, SCH_POWER, SCH_FLAGS, SCH_TEXT = (_factory.SCH_PARTS, _factory.SCH_LABELS, _factory.SCH_POWER,
                                                         _factory.SCH_FLAGS, _factory.SCH_TEXT)
SCH_WIRES = [w for w in _factory.SCH_WIRES if w not in _factory.HOLE_WIRES] + [list(_factory.HOLE_GND)]
SCH_JUNCTIONS = [j for j in _factory.SCH_JUNCTIONS if j not in _factory.HOLE_JUNCTIONS]

# ---------------------------------------------------------------- PCB
# (x, y, rotation) as in hardware/kicad/layout.py: the factory's arrangement stretched to this board, the module
# kept at the top with its antenna past the edge.
PCB_PARTS = {
    "U1": (50.0, 5.0, 0),
    "J2": (7.71, 15.4, 270),
    "F1": (19.29, 21.84, 270),
    "D2": (22.4, 36.47, 180),
    "J7": (5.0, 31.5, 0),
    "C1": (29.57, 32.2, 270),
    "R1": (25.0, 14.0, 270),
    "R2": (29.57, 14.0, 270),
    "R4": (26.43, 43.4, 270),
    "SW1": (22.71, 2.8, 0),
    "Q4": (9.29, 50.4, 90),
    "R13": (15.71, 54.07, 90),
    "R14": (20.71, 43.4, 270),
    "U2": (50.0, 38.5, 0),
    "R5": (39.29, 50.4, 0),
    "Q1": (55.0, 51.66, 0),
    "J3": (15.71, 64.4, 0),
    "J4": (43.57, 64.4, 0),
    "J5": (71.43, 64.4, 0),
    "SW2": (68.0, 2.8, 0),
    "R8": (68.43, 14.0, 270),
    "R7": (73.29, 14.0, 270),
    "R9": (78.14, 14.0, 270),
    "R10": (83.0, 14.0, 270),
    "R11": (87.86, 14.0, 270),
    "J1": (96.0, 12.6, 0),
    "J6": (96.0, 28.0, 0),
    "J8": (96.0, 42.0, 0),
    "Q2": (68.0, 43.4, 90),
    "D1": (76.37, 42.7, 0),
    "R3": (91.0, 52.64, 270),
    "R6": (86.29, 46.9, 270),
    "R12": (87.86, 37.1, 180),
    "Q3": (80.0, 49.7, 180),
}
PCB_PARTS.update({ref: (x, y, 0) for ref, (x, y) in HOLES.items()})

# Routes as in hardware/kicad/layout.py: (net, layer, points[, width]), and (net, (x, y)) for a wire link (a via).
# FIXED are drawn by hand; routes_auto holds what Freerouting added around them.
FIXED = []
FIXED_VIAS = []
ROUTES = FIXED + routes_auto.ROUTES
VIAS = FIXED_VIAS + routes_auto.VIAS
