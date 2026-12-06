"""The build sheet: what a person needs, beside the stamp and the drill file, to assemble the board.

The board has no silkscreen, so this text is the only place they learn which way a connector goes, which
holes are wire links, which legs take solder on both sides and what to keep off the module's bare underside.
It works on the board in memory (stamp_board.build()): a reloaded file has its back-only pads on the front again.
Positions are millimetres from the board's top-left corner, as seen from the front.
"""
import math
import re
from collections import Counter

import pcbnew

import rules

SAME = 0.5          # mm: two sides' longest lock-wall lines closer than this are no wall at all


def _mm(v):
    return pcbnew.ToMM(v)


def _natural(s):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)]


def _footprints(board):
    fps = board.GetFootprints()
    return sorted((fps[i] for i in range(len(fps))), key=lambda f: _natural(f.GetReference()))


def _pads(fp):
    return [fp.Pads()[i] for i in range(len(fp.Pads()))]


def _tracks(board, layer):
    """(net, start, end) of every plain track on `layer`, as VECTOR2I."""
    out = []
    for i in range(len(board.Tracks())):
        t = board.Tracks()[i].Cast()
        if t.GetClass() != "PCB_VIA" and t.GetLayer() == layer:
            out.append((t, t.GetNetname(), t.GetStart(), t.GetEnd()))
    return out


def both_sides(board):
    """Every through-hole pad with copper on both sides that a front track touches (an end of the track inside the pad's
    shape, not at its centre: three tracks end off-centre), as (ref.pad, net), sorted. Its front track needs the leg
    soldered on the front, though the stamp's resist reaches the back only."""
    front = _tracks(board, pcbnew.F_Cu)
    found = set()
    for fp in _footprints(board):
        for p in _pads(fp):
            if not (p.HasHole() and p.IsOnLayer(pcbnew.F_Cu) and p.IsOnLayer(pcbnew.B_Cu)):
                continue
            if any(net == p.GetNetname() and (p.HitTest(a) or p.HitTest(c)) for _, net, a, c in front):
                found.add((f"{fp.GetReference()}.{p.GetNumber()}", p.GetNetname()))
    return sorted(found, key=lambda r: _natural(r[0]))


def wall_side(fp):
    """The side of the pad row a connector draws its polarizing (lock) wall on, as seen on the board, or None when the
    footprint draws none. The wall is the long silkscreen lines parallel to the row on one side only (the Molex KK's
    two lines along its +y face), so the side with the longest such line wins. The footprint's graphics are read at
    their placed positions, so its rotation is already applied. "top", "bottom", "left" or "right" edge."""
    pads = _pads(fp)
    if len(pads) < 2:
        return None
    a, c = pads[0].GetPosition(), pads[-1].GetPosition()
    ux, uy = _mm(c.x - a.x), _mm(c.y - a.y)
    n = math.hypot(ux, uy)
    ux, uy = ux / n, uy / n
    cx, cy = (_mm(a.x + c.x) / 2, _mm(a.y + c.y) / 2)
    longest = {1: 0.0, -1: 0.0}
    for i in range(len(fp.GraphicalItems())):
        g = fp.GraphicalItems()[i].Cast()
        if g.GetClass() != "PCB_SHAPE" or g.GetShape() != pcbnew.SHAPE_T_SEGMENT or g.GetLayer() != pcbnew.F_SilkS:
            continue
        dx, dy = _mm(g.GetEnd().x - g.GetStart().x), _mm(g.GetEnd().y - g.GetStart().y)
        length = math.hypot(dx, dy)
        if length == 0 or abs(dx * uy - dy * ux) > 0.01 * length:          # not parallel to the row
            continue
        off = (_mm(g.GetStart().x) - cx) * -uy + (_mm(g.GetStart().y) - cy) * ux
        if abs(off) > 0.5:                                                 # on the row itself: no side
            longest[1 if off > 0 else -1] = max(longest[1 if off > 0 else -1], length)
    if abs(longest[1] - longest[-1]) < SAME:
        return None
    sign = 1 if longest[1] > longest[-1] else -1
    nx, ny = -uy * sign, ux * sign
    if abs(ny) >= abs(nx):
        return "bottom" if ny > 0 else "top"
    return "right" if nx > 0 else "left"


def _hole(d):
    s = f"{d:.1f}"
    return s if abs(float(s) - d) < 0.005 else f"{d:.2f}"


def _drills(board):
    count = Counter()
    for fp in _footprints(board):
        for p in _pads(fp):
            if p.HasHole():
                size = p.GetDrillSize()
                x, y = round(_mm(size.x), 2), round(_mm(size.y), 2)
                count[(x,) if x == y else (x, y)] += 1
    for i in range(len(board.Tracks())):
        t = board.Tracks()[i].Cast()
        if t.GetClass() == "PCB_VIA":
            count[(round(_mm(t.GetDrillValue()), 2),)] += 1
    return [f"  {' x '.join(_hole(d) for d in k)} mm  x {n}" for k, n in sorted(count.items())]


def _connectors(board):
    lines = []
    for fp in _footprints(board):
        ref = fp.GetReference()
        if not ref.startswith("J"):
            continue
        pins = "  ".join(f"{p.GetNumber()} {p.GetNetname()} ({_mm(p.GetPosition().x):5.1f}, {_mm(p.GetPosition().y):5.1f})"
                         for p in _pads(fp))
        side = wall_side(fp)
        lines.append(f"  {ref}  {pins}" + (f"  lock wall toward the {side} edge" if side else ""))
    return lines


def _insulate(board, lay):
    """(ref, nets) for each part of lay.INSULATE that front tracks cross the courtyard of."""
    front = _tracks(board, pcbnew.F_Cu)
    out = []
    for ref in lay.INSULATE:
        yard = board.FindFootprintByReference(ref).GetCourtyard(pcbnew.F_CrtYd).COutline(0)
        nets = sorted({net for t, net, _, _ in front if t.GetEffectiveShape().Collide(yard, 0)})
        if nets:
            out.append((ref, nets))
    return out


def text(board, lay):
    stats = rules.necks(board, lay)[1]
    w, h = lay.BOARD
    legs = both_sides(board)
    vias = sorted((board.Tracks()[i].Cast() for i in range(len(board.Tracks())) if board.Tracks()[i].Cast().GetClass() == "PCB_VIA"),
                  key=lambda v: (v.GetPosition().x, v.GetPosition().y))
    head = [lay.TITLE["title"], f"Board: {w:.1f} x {h:.1f} mm, two-sided"]
    sections = [["Drill", *_drills(board)],
                [f"Wire links: {len(vias)} ({_hole(lay.VIA[1])} mm hole, a wire soldered on both sides)",
                 *(f"  ({_mm(v.GetPosition().x):5.1f}, {_mm(v.GetPosition().y):5.1f})  {v.GetNetname()}" for v in vias)],
                [f"Solder on both sides: {len(legs)} legs", *(f"  {ref_pad:<6} {net}" for ref_pad, net in legs)],
                ["Connectors: pin 1 first, as seen from the front", *_connectors(board)]]
    ins = _insulate(board, lay)
    if ins:
        sections.append(["Mount raised or insulate (bare front copper under the body)",
                         *(f"  {ref}  {', '.join(nets)}" for ref, nets in ins)])
    sections.append([f"Necks: longest {stats['longest']:.1f} mm, {stats['total']:.1f} mm of track under {lay.TRACK:.1f} mm in all"])
    return "\n\n".join("\n".join(part) for part in [head, *sections]) + "\n"
