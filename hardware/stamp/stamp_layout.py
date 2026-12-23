"""Where everything sits on the home-made board, and the rules its copper keeps. The only place its geometry lives.

Millimetres, origin at the board's top-left corner, y down, as in hardware/kicad/layout.py. The schematic
is the factory's sheet, less the mounting holes' ground wiring: the holes here are plain.
"""
import routes_auto
from factory import layout as _factory

NAME = "fan_controller_stamp"     # the project: its files are NAME.kicad_*

# the board, its holes, and the rules its copper keeps
BOARD = (100.0, 70.0)
HOLES = {"H1": (4.0, 4.0), "H2": (96.0, 4.0), "H3": (4.0, 66.0), "H4": (96.0, 66.0)}
GAP, TRACK, MIN_FEATURE = 1.0, 2.0, 1.0
VIA = (2.5, 0.8)                 # a wire link: pad, hole
NECK_MAX = 14.0                  # mm of track under TRACK, measured from the pad's centre; the longest is TACH2's, 13.3
LINK_CEILING = 2                 # most wire links the board may have: TX and RX, which have no two-sided pin
INSULATE = ("U2",)               # modules whose underside has bare pads or vias: a front track under one needs it mounted raised or insulated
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
# (x, y, rotation) as in hardware/kicad/layout.py: the factory's arrangement on a board with 3 mm lanes. The module
# stays at the top, 3 mm lower than flush so its top pins have room to neck out: 4.1 mm of it overhangs the top
# edge, and the other 3.2 mm of its 7.3 mm antenna keep-out is bare board, with no copper on either side. 12 V
# comes in on the left, the fans sit along the bottom, the serial and sensor headers on the right. The fan
# connectors face so that PWM is J5's first pin, J4's last and J3's first, and D1 stands between J4 and J3: PWM's
# arc on the back then shuts in only J5 and J4's GND and TACH pins and D1's GND, which leave through Q1 and D1 on
# the front and the pull-ups R4 and R8 straddling the arc. U2 sits mid-board so GND from both edges meets under
# it, with C1 between its top pins.
PCB_PARTS = {
    "U1": (50.0, 8.0, 0),
    # top-left
    "SW1": (10.0, 4.0, 0),
    "R1": (25.0, 2.2, 270),
    "R2": (21.0, 5.5, 270),
    # left edge
    "J2": (6.5, 15.5, 270),
    "F1": (20.0, 17.0, 0),
    "Q4": (14.0, 24.5, 0),
    "R13": (11.0, 30.92, 0),
    "J7": (6.5, 36.0, 180),
    "D2": (13.0, 40.0, 0),
    # 12 V switch, bottom-left
    "R6": (25.5, 47.0, 180),
    "R3": (20.0, 50.5, 270),
    "Q2": (6.5, 51.0, 270),
    "R12": (12.0, 57.0, 0),
    "Q3": (13.0, 62.5, 0),
    # middle
    "C1": (48.0, 25.0, 0),
    "R14": (37.6, 24.0, 270),
    "U2": (49.5, 37.0, 90),
    "R5": (34.6, 39.5, 270),
    # fans along the bottom: J5 (TACH3) left, J4 (TACH2), J3 (TACH1) right
    "J5": (31.62, 64.4, 180),
    "J4": (45.0, 64.4, 0),
    "J3": (74.62, 64.4, 180),
    "R4": (26.54, 59.0, 90),
    "Q1": (45.0, 58.0, 180),
    "R8": (51.3, 58.0, 90),
    "D1": (59.5, 66.5, 90),
    "R7": (69.54, 58.0, 90),
    # right
    "R9": (68.4, 15.0, 270),
    "R10": (65.4, 26.0, 270),
    "R11": (62.4, 29.0, 270),
    "J1": (88.0, 10.0, 0),
    "SW2": (88.0, 25.5, 90),
    "J6": (88.0, 30.0, 0),
    "J8": (93.0, 30.0, 0),                   # beside J6, the same way up: a sensor plugs into either the same way
}
PCB_PARTS.update({ref: (x, y, 0) for ref, (x, y) in HOLES.items()})

# Routes as in hardware/kicad/layout.py: (net, layer, points[, width]), and (net, (x, y)) for a wire link (a via).
# FIXED are drawn by hand; routes_auto holds what Freerouting added around them (nothing: the hand routes are
# complete, and Freerouting refuses the last few connections at the exact 1 mm gaps it reads as violations).
FIXED = [
    # ---- the module's left column: 1 mm necks straight out at its 2 mm pitch, a staircase whose lower pads turn
    # first, each widening once its lane is 3 mm from both neighbours. RST and EN go up past the unused ADC pad.
    ("RST", "F.Cu", ["U1.1", (40.4, 4.5), (40.4, 3.5)], 1.0),
    ("RST", "F.Cu", [(40.4, 3.5), (40.4, 2.2), "R1.1"]),
    ("RST", "B.Cu", ["R1.1", (18.3, 2.2), (16.5, 4.0), "SW1.1"]),        # SW1.1 is the left pin; both pins of 1 joined
    ("EN", "F.Cu", ["U1.3", (39.1, 8.5), (39.1, 8.0)], 1.0),
    ("EN", "F.Cu", [(39.1, 8.0), (39.1, 7.0), (23.0, 7.0), "R2.1"]),      # between R1's pins
    ("IO16", "F.Cu", ["U1.4", (37.0, 10.5), (36.5, 10.0)], 1.0),
    ("IO16", "F.Cu", [(36.5, 10.0), (28.6, 10.0), (28.6, 45.0), (25.8, 46.8)]),   # 2 mm between EN and TACH3 once
    #                                                     past EN's turn; ends inside R6.1, clear of 3V3
    ("TACH3", "F.Cu", ["U1.5", (31.6, 12.5), (31.6, 13.0)], 1.0),
    ("TACH3", "F.Cu", [(31.6, 13.0), (31.6, 56.5), "R4.1"]),
    ("IO12", "F.Cu", ["U1.6", (34.6, 14.5), (34.6, 15.0)], 1.0),
    ("IO12", "F.Cu", [(34.6, 15.0), "R5.1"]),
    ("IO13", "F.Cu", ["U1.7", (37.6, 16.5), (37.6, 17.0)], 1.0),
    ("IO13", "F.Cu", [(37.6, 17.0), "R14.1"]),
    ("IO13", "B.Cu", ["R14.1", (35.0, 22.3), (19.08, 22.3)]),            # under the left lanes to Q4
    ("IO13", "B.Cu", [(19.08, 22.3), "Q4.3"], 1.5),
    ("3V3", "F.Cu", ["U1.8", (40.6, 18.5), (40.6, 19.0)], 1.0),
    ("3V3", "F.Cu", [(40.6, 19.0), (40.6, 31.62), "R14.2"]),
    ("3V3", "F.Cu", [(40.6, 23.0), (47.0, 23.0)]),
    ("3V3", "F.Cu", ["C1.1", (48.0, 23.0), (47.0, 23.0)], 1.5),
    ("3V3", "B.Cu", ["C1.1", (48.0, 27.0), (46.8, 28.2)], 1.5),          # C1 sits between the regulator's top pins
    ("3V3", "B.Cu", [(46.8, 28.2), "U2.3"]),

    # ---- the right column, mirrored; TX and RX change sides at once, a link each, and run along the top on the back
    ("TX", "F.Cu", ["U1.22", (60.0, 4.5), (61.5, 2.3)], 1.0),
    ("TX", "B.Cu", [(61.5, 2.3), (88.0, 2.3), (88.0, 7.6)]),
    ("TX", "B.Cu", [(88.0, 7.6), "J1.1"], 1.5),                           # the row's end pin, left along the row
    ("RX", "F.Cu", ["U1.21", (63.0, 6.5), (64.5, 5.6)], 1.0),
    ("RX", "B.Cu", [(64.5, 5.6), (84.0, 5.6), (84.0, 12.54)]),
    ("RX", "B.Cu", [(84.0, 12.54), "J1.2"], 1.5),
    ("TACH1", "F.Cu", ["U1.20", (66.5, 8.5), (67.8, 7.2)], 1.0),         # up into the room RX's link leaves
    ("TACH1", "F.Cu", [(67.8, 7.2), (74.4, 7.2), (74.4, 56.0), (72.4, 58.0), "R7.1"]),
    ("TACH2", "F.Cu", ["U1.19", (70.9, 10.5)], 1.0),
    ("TACH2", "F.Cu", [(70.9, 10.5), (71.4, 10.5), (71.4, 40.0), (53.2, 56.0), (51.5, 57.6)]),   # ends inside R8.1
    ("IO0", "F.Cu", ["U1.18", (68.4, 12.5), (68.4, 13.0)], 1.0),
    ("IO0", "F.Cu", [(68.4, 13.0), "R9.1"]),
    ("DQ", "F.Cu", ["U1.17", (65.4, 14.5), (65.4, 15.0)], 1.0),
    ("DQ", "F.Cu", [(65.4, 15.0), "R10.1"]),
    ("IO15", "F.Cu", ["U1.16", (62.4, 16.5), (62.4, 17.0)], 1.0),
    ("IO15", "F.Cu", [(62.4, 17.0), "R11.1"]),
    ("GND", "F.Cu", ["U1.15", (59.4, 18.5), (59.4, 19.0)], 1.0),
    ("GND", "F.Cu", [(59.4, 19.0), (59.4, 23.0), (52.0, 23.0)]),
    ("GND", "F.Cu", ["C1.2", (50.5, 23.0), (52.0, 23.0)], 1.5),
    ("GND", "B.Cu", ["C1.2", (50.5, 27.0), (51.7, 28.2)], 1.5),
    ("GND", "B.Cu", [(51.7, 28.2), "U2.4", (54.07, 36.3), "U2.2"]),

    # ---- serial and sensor headers, right edge: J1's GND necks east to the edge trunk, the rest west. J8 stands
    # beside J6 the same way up, each pin a neck straight across from J6's; their GND leaves downward between them.
    ("GND", "B.Cu", ["J1.3", (90.5, 15.08)], 1.5),
    ("3V3", "B.Cu", ["J6.1", (85.5, 30.0), (85.5, 28.3)], 1.5),
    ("DQ", "B.Cu", ["J6.2", (84.8, 32.54), (84.8, 33.0)], 1.5),
    ("3V3", "B.Cu", ["J6.1", "J8.1"], 1.5),
    ("DQ", "B.Cu", ["J6.2", "J8.2"], 1.5),
    ("GND", "B.Cu", ["J6.3", (90.5, 35.08), "J8.3"], 1.5),
    ("GND", "B.Cu", [(90.5, 35.08), (90.5, 36.3)], 1.5),

    # ---- flow sensor and supply, left edge
    ("FLOW", "B.Cu", ["J7.3", "R13.1"], 1.5),
    ("GND", "B.Cu", ["J7.2", (3.0, 33.46)], 1.5),
    ("+12V", "B.Cu", ["J7.1", (9.0, 36.0)], 1.5),
    ("+12V", "B.Cu", [(9.0, 36.0), "D2.1"]),
    ("GND", "B.Cu", ["Q4.1", (14.0, 22.3)], 1.5),
    ("Q4_B", "F.Cu", ["Q4.2", (16.54, 26.7)], 1.5),
    ("Q4_B", "F.Cu", [(16.54, 26.7), "R13.2"]),
    ("+12V_IN", "B.Cu", ["J2.1", "F1.1"]),
    ("+12V_FUSED", "F.Cu", ["F1.2", (22.55, 37.0), "D2.2"]),
    ("+12V", "B.Cu", ["D2.1", (13.0, 43.8), (44.93, 43.8), "U2.1"]),     # the regulator's input, under R5
    ("+12V", "B.Cu", ["R12.2", (15.0, 55.6), (15.0, 45.0), (13.8, 43.8)]),

    # ---- the 12 V switch, bottom-left: Q2 and Q3's pins neck square to their rows
    ("GND", "B.Cu", ["Q2.1", (3.0, 51.0)], 1.5),
    ("Q2_B", "F.Cu", ["Q2.2", (9.0, 53.54), (9.0, 52.8)], 1.5),
    ("Q2_B", "F.Cu", [(9.0, 52.8), "R6.2"]),
    ("GATE", "F.Cu", ["Q2.3", (9.0, 56.08), (9.0, 56.8)], 1.5),
    ("GATE", "F.Cu", [(9.0, 56.8), "R12.1", (13.0, 60.3)]),
    ("GATE", "F.Cu", [(13.0, 60.3), "Q3.1"], 1.5),
    ("+12V", "F.Cu", ["Q3.3", (18.08, 60.3)], 1.5),
    ("+12V", "F.Cu", [(18.08, 60.3), "R12.2"]),
    ("+12V_SW", "B.Cu", ["Q3.2", (15.54, 65.5)], 1.5),
    ("IO16", "B.Cu", ["R3.1", (22.5, 50.5)], 1.5),
    ("IO16", "B.Cu", [(22.5, 50.5), "R6.1"]),
    ("3V3", "F.Cu", ["R3.2", (22.5, 53.04)], 1.5),

    # ---- the fans, along the bottom. +12V_SW runs under the rows on the back, every pin 2 necking down to it and D1
    # standing on it; the rest neck up. PWM's arc above the rows joins J5's first pin, J4's last and J3's first, so it
    # shuts in J5 and J4's GND and TACH: TACH leaves through the pull-ups R4 and R8 under the arc, GND through Q1.
    ("+12V_SW", "B.Cu", [(15.54, 65.5), (15.54, 67.9), (29.08, 67.9), (47.54, 67.9), (59.5, 67.9), (72.08, 67.9)]),
    ("+12V_SW", "B.Cu", [(59.5, 67.9), "D1.1"]),
    ("+12V_SW", "B.Cu", ["J5.2", (29.08, 67.9)], 1.5),
    ("+12V_SW", "B.Cu", ["J4.2", (47.54, 67.9)], 1.5),
    ("+12V_SW", "B.Cu", ["J3.2", (72.08, 67.9)], 1.5),
    ("PWM", "B.Cu", ["J5.4", (24.0, 62.0), (23.1, 61.1)], 1.5),
    ("PWM", "B.Cu", ["J4.4", (52.62, 62.0), (54.2, 60.4)], 1.5),
    ("PWM", "B.Cu", ["J3.4", (67.0, 62.0), (66.1, 61.1)], 1.5),
    ("PWM", "B.Cu", ["Q1.3", (39.92, 55.0)], 1.5),
    ("PWM", "B.Cu", [(23.1, 61.1), (23.1, 55.0), (39.92, 55.0), (54.2, 55.0), (66.1, 55.0), (66.1, 61.1)]),  # between
    ("PWM", "B.Cu", [(54.2, 55.0), (54.2, 60.4)]),                       # R4's and R8's pins; down to J4's
    ("TACH3", "B.Cu", ["J5.3", "R4.1"], 1.5),
    ("TACH2", "B.Cu", ["J4.3", (50.08, 61.5), "R8.1"], 1.5),
    ("TACH1", "B.Cu", ["J3.3", "R7.1"], 1.5),
    ("GND", "B.Cu", ["J5.1", (31.62, 62.0)], 1.5),
    ("GND", "B.Cu", [(31.62, 62.0), (45.0, 62.0)]),
    ("GND", "B.Cu", ["J4.1", (45.0, 62.0), "Q1.1"], 1.5),
    ("GND", "B.Cu", ["J3.1", (74.62, 62.0), (75.5, 61.1)], 1.5),
    ("GND", "F.Cu", ["Q1.1", (45.0, 56.0), (46.2, 54.8)], 1.5),
    ("GND", "F.Cu", [(46.2, 54.8), (48.3, 52.7), (48.3, 30.7), (50.5, 28.5)]),   # up between the regulator's pins to C1
    ("GND", "F.Cu", ["C1.2", (50.5, 28.5)], 1.5),
    ("GND", "F.Cu", ["Q1.1", (45.0, 60.3)], 1.5),
    ("GND", "F.Cu", [(45.0, 60.3), (45.7, 61.0), (57.4, 61.0), "D1.2"]),       # D1's GND, shut in by PWM on the back
    ("Q1_B", "F.Cu", ["Q1.2", (42.46, 56.0), (41.3, 54.8)], 1.5),
    ("Q1_B", "F.Cu", [(41.3, 54.8), "R5.2"]),

    # ---- GND: a tree of 2 mm tracks, no fill. The west edge on the back (SW1, J2, J7, Q2) reaches the regulator's
    # pins under its body from Q4, between R13's pins; the right edge (J1, SW2, J6, J8) runs down to a line along
    # y 47.3 that takes R11, J3 and the regulator. U1 and C1 are on the front.
    ("GND", "B.Cu", [(16.5, 8.5), "SW1.2", (4.5, 8.5), (3.0, 10.0), (3.0, 20.58), (3.0, 33.46), (3.0, 51.0)]),
    ("GND", "B.Cu", [(3.0, 20.58), "J2.2", (14.0, 22.3)]),
    ("GND", "B.Cu", ["Q4.1", (14.0, 26.7)], 1.5),
    ("GND", "B.Cu", [(14.0, 26.7), (14.81, 27.5), (14.81, 34.0), (17.1, 36.3), (54.07, 36.3)]),
    ("GND", "B.Cu", [(90.5, 15.08), (92.5, 15.08), (92.5, 19.0), "SW2.2", (96.9, 25.5), (96.9, 47.3), (90.5, 47.3),
                     (75.5, 47.3), (62.4, 47.3), (56.0, 47.3), "U2.2"]),                 # round J8's outer side
    ("GND", "B.Cu", [(90.5, 36.3), (90.5, 47.3)]),
    ("GND", "B.Cu", ["R11.2", (62.4, 47.3)]),
    ("GND", "B.Cu", [(75.5, 61.1), (75.5, 47.3)]),

    # ---- 3V3 on the back from the regulator: north under the module's left column to R1 and R2, east under it to
    # R9, and down between R11's pins to R10
    ("3V3", "B.Cu", ["U2.3", (44.0, 28.4), (44.0, 20.5), (44.0, 10.0), (26.6, 10.0), "R1.2", "R2.2"]),
    ("3V3", "B.Cu", [(44.0, 20.5), (58.5, 20.5), (66.4, 20.5), "R9.2"]),
    ("3V3", "B.Cu", [(58.5, 20.5), (58.5, 32.81), (64.6, 32.81), "R10.2"]),
    # and on the front from R1 down a corridor between +12V_FUSED and IO16, under R6, to R3 and R4; on the back from
    # R4 to the fans' pull-ups R8 and R7, which the GND lines and the PWM arc shut in
    ("3V3", "F.Cu", [(25.5, 10.3), (25.6, 11.0), (25.6, 41.0), (22.4, 44.2), (22.4, 47.8), (23.6, 49.4), (23.6, 50.5),
                     "R4.2"]),                                            # starts inside R1.2, its end clear of EN
    ("3V3", "F.Cu", [(23.6, 50.5), (23.6, 53.04), (22.5, 53.04)]),
    ("3V3", "B.Cu", ["R4.2", (27.52, 50.38), "R8.2", "R7.2"]),
    ("IO0", "B.Cu", ["R9.1", (72.4, 19.0), (88.0, 19.0), "SW2.1"]),          # SW2.1 is the lower pin; both joined
    # the sensor headers' 3V3 from R9 and DQ from R10, on the back below IO0
    ("3V3", "B.Cu", ["R9.2", (70.5, 24.7), (81.9, 24.7), (85.5, 28.3)]),
    ("DQ", "B.Cu", ["R10.1", (67.5, 28.1), (75.5, 28.1), (80.4, 33.0), (84.8, 33.0)]),
]
FIXED_VIAS = [("TX", (61.5, 2.3)), ("RX", (64.5, 5.6))]
ROUTES = FIXED + routes_auto.ROUTES
VIAS = FIXED_VIAS + routes_auto.VIAS
