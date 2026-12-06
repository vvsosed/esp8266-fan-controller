"""Where everything sits on the home-made board, and the rules its copper keeps. The only place its geometry lives.

Millimetres, origin at the board's top-left corner, y down, as in hardware/kicad/layout.py. The schematic
is the factory's sheet, less the mounting holes' ground wiring: the holes here are plain.
"""
from factory import layout as _factory

# the rule values (Task 3 adds PCB_PARTS, Task 6 the routes)
BOARD = (100.0, 70.0)
HOLES = {"H1": (4.0, 4.0), "H2": (96.0, 4.0), "H3": (4.0, 66.0), "H4": (96.0, 66.0)}
GAP, TRACK, MIN_FEATURE = 1.0, 2.0, 1.0
VIA = (2.5, 0.8)                 # a wire link: pad, hole
NECK_MAX = 15.0                  # mm of track under TRACK, measured from the pad's centre; tightened in Task 6
LINK_CEILING = None              # set in Task 6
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
