"""The home-made board's PCB: the factory build, then what stamped, unplated copper needs on top of it.

narrow() opens every gap inside a footprint to GAP, one_sided() takes the front copper off the parts soldered from
the back only, keepouts() draws the rule areas that keep tracks and wire links (vias) where the stamps allow them.
"""
import math
from types import SimpleNamespace

import pcbnew

import factory
import stamp_layout
import stamp_netlist

ALL = (pcbnew.PADSTACK.ALL_LAYERS,) if hasattr(pcbnew, "PADSTACK") else ()     # KiCad 10 sizes a pad per layer
TOLERANCE = 0.005           # mm: a gap of exactly GAP is enough, floating error must not call it short
STEP = 0.1                  # mm: a narrowed pad's width is rounded down to this
ANTENNA_TOP = -15.0         # mm: where the module's front rule area starts, past the antenna above the board's top edge
SIDES = 24                  # a round keep-out is this polygon, drawn around its circle
PAST_PAD = 0.05             # mm: a back-only pad's front keep-out reaches at least this far past the pad's copper


def mm(v):
    return pcbnew.FromMM(v)


def pads(board, spec):
    """"J1" gives every pad of J1, "D2.1" its pad 1 (both pads, where a part has two of one number)."""
    ref, _, num = spec.partition(".")
    fp = board.FindFootprintByReference(ref)
    if fp is None:
        raise KeyError(spec)
    ps = fp.Pads()
    return [ps[i] for i in range(len(ps)) if not num or ps[i].GetNumber() == num]


def _footprints(board):
    fps = board.GetFootprints()
    return [fps[i] for i in range(len(fps))]


def _copper_layer(pad):
    return pcbnew.F_Cu if pad.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu


def _short(a, b, gap):
    """True when pads a and b come closer than `gap`, by KiCad's own shape geometry."""
    return a.GetEffectiveShape(_copper_layer(a)).Collide(b.GetEffectiveShape(_copper_layer(b)), gap)


def narrow(board, lay=stamp_layout):
    """Every pad under GAP from its nearest neighbour in the same footprint is narrowed toward it, to the centre distance
    less GAP rounded down to STEP, lengthened the other way to PAD_LONG, and made oval. Sizes are in the pad's own
    frame, so the neighbour's direction is turned into it first. All sizes are decided before any pad changes."""
    short, step = mm(lay.GAP - TOLERANCE), mm(STEP)
    new = []
    for fp in _footprints(board):
        ps = [p for p in pads(board, fp.GetReference()) if p.IsOnCopperLayer()]
        for a in ps:
            near = [b for b in ps if b is not a and _short(a, b, short)]
            if not near:
                continue
            v = min((b.GetPosition() - a.GetPosition() for b in near), key=lambda v: math.hypot(v.x, v.y))
            across = (round(math.hypot(v.x, v.y)) - mm(lay.GAP)) // step * step
            t = math.radians(a.GetOrientationDegrees())             # undo the pad's rotation (KiCad: counter-clockwise, y down)
            along_x = abs(v.x * math.cos(t) - v.y * math.sin(t)) >= abs(v.x * math.sin(t) + v.y * math.cos(t))
            s = a.GetSize(*ALL)
            w, h = (min(s.x, across), max(s.y, mm(lay.PAD_LONG))) if along_x else (max(s.x, mm(lay.PAD_LONG)), min(s.y, across))
            new.append((a, pcbnew.VECTOR2I(int(w), int(h))))
    for a, s in new:
        a.SetSize(*ALL, s)
        a.SetShape(*ALL, pcbnew.PAD_SHAPE_OVAL)
    for ref, drill in lay.ROW_HOLE.items():
        for p in pads(board, ref):
            p.SetDrillSize(pcbnew.VECTOR2I(mm(drill), mm(drill)))


def one_sided(board, lay=stamp_layout):
    """BACK_ONLY pads keep their hole but have copper and mask on the back only."""
    for spec in lay.BACK_ONLY:
        for p in pads(board, spec):
            # Only this board in memory keeps it: KiCad's loader puts a plated pad back on both sides, so the saved file
            # can't. Checks use the built board, and in KiCad's DRC the pad's front keep-out stands in for it.
            layers = pcbnew.LSET()
            layers.AddLayer(pcbnew.B_Cu)
            layers.AddLayer(pcbnew.B_Mask)
            p.SetLayerSet(layers)


def _area(board, name, layers, points, tracks):
    """A rule area that keeps out vias, and tracks too if `tracks`; points in nm."""
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetDoNotAllowTracks(tracks)
    z.SetDoNotAllowVias(True)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    z.SetDoNotAllowZoneFills(False)
    z.SetLayerSet(layers)
    z.SetZoneName(name)
    o = z.Outline()
    o.NewOutline()
    for x, y in points:
        o.Append(int(x), int(y))
    board.Add(z)


def _box(box):
    return [(box.GetLeft(), box.GetTop()), (box.GetRight(), box.GetTop()), (box.GetRight(), box.GetBottom()), (box.GetLeft(), box.GetBottom())]


def _round(centre, radius):
    """A SIDES-gon whose sides touch the circle of `radius` (nm) around `centre`: the whole circle is inside it."""
    r = radius / math.cos(math.pi / SIDES)
    return [(centre.x + r * math.cos(2 * math.pi * k / SIDES), centre.y + r * math.sin(2 * math.pi * k / SIDES)) for k in range(SIDES)]


def _reach(pad):
    """How far the pad's copper reaches from its centre (nm), on KiCad's outline of it drawn a little outside."""
    poly = pcbnew.SHAPE_POLY_SET()
    pad.TransformShapeToPolygon(poly, _copper_layer(pad), 0, mm(0.005), pcbnew.ERROR_OUTSIDE)
    c, o = pad.GetPosition(), poly.Outline(0)
    return max(math.hypot(o.CPoint(k).x - c.x, o.CPoint(k).y - c.y) for k in range(o.PointCount()))


def _courtyard(fp):
    fp.BuildCourtyardCaches()
    return fp.GetCourtyard(pcbnew.F_CrtYd).BBox()


def keepouts(board, lay=stamp_layout):
    """The rule areas, named for what they guard:
    "module front"   F.Cu, no tracks or links between the module's pad columns: nothing insulates its underside;
    "module links"   no links under the module or within GAP of it;
    "links REF"      no links under any other part's courtyard (the holes have none);
    "hole REF"       no tracks or links within HOLE_CLEAR of a mounting hole's centre, so a screw head touches nothing;
    "front REF.PAD"  F.Cu, no tracks or links within GAP of a back-only pad's hole, nor on the front copper KiCad gives
                     the pad when it loads the file: KiCad alone would take a front track ending there as connected."""
    front, both = pcbnew.LSET(), pcbnew.LSET.AllCuMask(2)
    front.AddLayer(pcbnew.F_Cu)
    u1 = board.FindFootprintByReference("U1")
    cy = _courtyard(u1)
    x = u1.GetPosition().x
    side = pads(board, "U1")
    left = max(p.GetBoundingBox().GetRight() for p in side if p.GetPosition().x < x)
    right = min(p.GetBoundingBox().GetLeft() for p in side if p.GetPosition().x > x)
    _area(board, "module front", front, [(left, mm(ANTENNA_TOP)), (right, mm(ANTENNA_TOP)), (right, cy.GetBottom()), (left, cy.GetBottom())], True)
    cy.Inflate(mm(lay.GAP))
    _area(board, "module links", both, _box(cy), False)
    for fp in _footprints(board):
        ref = fp.GetReference()
        if ref != "U1" and ref not in lay.HOLES:
            _area(board, f"links {ref}", both, _box(_courtyard(fp)), False)
    for ref in lay.HOLES:
        _area(board, f"hole {ref}", both, _round(board.FindFootprintByReference(ref).GetPosition(), mm(lay.HOLE_CLEAR)), True)
    for spec in lay.BACK_ONLY:
        for p in pads(board, spec):
            name = f"front {spec.split('.')[0]}.{p.GetNumber()}"
            radius = max(p.GetDrillSizeX() / 2 + mm(lay.GAP), _reach(p) + mm(PAST_PAD))
            _area(board, name, front, _round(p.GetPosition(), radius), True)


def build(lay=stamp_layout, routed=True):
    """The board: the factory build with this board's rules, then narrow, one_sided and keepouts. Unrouted, only the
    hand-drawn routes (FIXED, FIXED_VIAS) go on it: that is the board Freerouting starts from."""
    import stamp_gen                                         # here, not at the top: stamp_gen imports this module
    view = SimpleNamespace(**vars(lay))
    view.ROUTES, view.VIAS = (lay.ROUTES, lay.VIAS) if routed else (lay.FIXED, lay.FIXED_VIAS)
    board = factory.board.build(stamp_netlist.PARTS, stamp_netlist.NETS, view, rules=lay.RULES, sheet=stamp_gen.NAME + ".kicad_sch")
    narrow(board, lay)
    one_sided(board, lay)
    keepouts(board, lay)
    return board
