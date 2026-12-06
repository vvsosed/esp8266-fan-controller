"""The build sheet: what a person needs, beside the stamp and the drill file, to assemble the board.

The board has no silkscreen, so this text is the only place they learn which way a connector goes, which
holes are wire links, which legs take solder on both sides and what to keep off the module's bare underside.
It works on the board in memory (stamp_board.build()): a reloaded file has its back-only pads on the front again.
Positions are millimetres from the board's top-left corner, as seen from the front.
"""
import math
import re
from collections import Counter

import factory
import pcbnew

import rules
import stamp_netlist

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


def _legs(board):
    """(ref.pad, net, (x, y)) of every through-hole pad with copper on both sides that a same-net front track reaches:
    the track's shape meets the pad's front shape, wherever its ends are (three end off-centre, and a track may pass
    over a pad), as KiCad's own connectivity sees it. Sorted by reference."""
    front = _tracks(board, pcbnew.F_Cu)
    found = []
    for fp in _footprints(board):
        for p in _pads(fp):
            if not (p.HasHole() and p.IsOnLayer(pcbnew.F_Cu) and p.IsOnLayer(pcbnew.B_Cu)):
                continue
            shape = p.GetEffectiveShape(pcbnew.F_Cu)
            if any(net == p.GetNetname() and t.GetEffectiveShape().Collide(shape, 0) for t, net, _, _ in front):
                found.append((f"{fp.GetReference()}.{p.GetNumber()}", p.GetNetname(),
                              (_mm(p.GetPosition().x), _mm(p.GetPosition().y))))
    return sorted(found, key=lambda r: _natural(r[0]))


def both_sides(board):
    """(ref.pad, net) of every leg that needs solder on both sides: a front track meets the pad, and the pad has
    copper on both sides, so the front track's only joint to the pad may be the solder on the front."""
    return [(ref_pad, net) for ref_pad, net, _ in _legs(board)]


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


def holes(board):
    """Every hole to drill, pads and wire links both, as (x, y, size) in mm: size is (d,) round or (dx, dy) oval."""
    out = []
    for fp in _footprints(board):
        for p in _pads(fp):
            if p.HasHole():
                size = p.GetDrillSize()
                x, y = round(_mm(size.x), 2), round(_mm(size.y), 2)
                out.append((_mm(p.GetPosition().x), _mm(p.GetPosition().y), (x,) if x == y else (x, y)))
    for i in range(len(board.Tracks())):
        t = board.Tracks()[i].Cast()
        if t.GetClass() == "PCB_VIA":
            out.append((_mm(t.GetPosition().x), _mm(t.GetPosition().y), (round(_mm(t.GetDrillValue()), 2),)))
    return out


def _drills(board):
    count = Counter(size for _, _, size in holes(board))
    return [f"  {' x '.join(_hole(d) for d in k)} mm  x {n}" for k, n in sorted(count.items())]


LEGEND_AT = (77.0, 39.0)        # mm: top-left of the drill map's legend, over bare board (a test keeps holes out of it)
SCALE_AT = (7.4, 69.3)          # the scale bar's left end
SIDE_AT = (43.5, 4.0)           # the "FRONT" label's centre (baseline), between the two top holes
SIDE_TEXT = "FRONT: a cross marks a hole"
SIDE_HALF = 15.0                # mm: half the label's width, with some margin, for the keep-clear test


def drill_map(board, lay):
    """The drilling template as SVG at 1:1 (the page is the board, in millimetres): the outline, each hole as its drill
    circle with a centre cross, a legend of sizes and counts and a 50 mm scale bar to check the print against. kicad-cli's
    drill map is fitted to an A4 page, and its plots leave out the wire links. Plain text with fixed formatting, so the
    file is the same on every run."""
    w, h = lay.BOARD
    f = lambda v: f"{v:.3f}".rstrip("0").rstrip(".")
    out = ['<?xml version="1.0" standalone="no"?>',
           f'<svg xmlns="http://www.w3.org/2000/svg" width="{f(w)}mm" height="{f(h)}mm" viewBox="0 0 {f(w)} {f(h)}">',
           f'<title>{lay.TITLE["title"]}: drill template, 1:1</title>',
           '<g fill="none" stroke="black" stroke-width="0.15">',
           f'<rect class="outline" x="0" y="0" width="{f(w)}" height="{f(h)}"/>']
    for x, y, size in sorted(holes(board), key=lambda r: (r[1], r[0])):
        dx, dy = size[0], size[-1]
        arm = max(dx, dy) / 2 + 0.5
        out.append(f'<ellipse class="hole" cx="{f(x)}" cy="{f(y)}" rx="{f(dx / 2)}" ry="{f(dy / 2)}"/>')
        out.append(f'<path class="cross" d="M{f(x - arm)} {f(y)}H{f(x + arm)}M{f(x)} {f(y - arm)}V{f(y + arm)}"/>')
    out.append("</g>")
    lx, ly = LEGEND_AT
    out.append('<g font-family="sans-serif" font-size="2" fill="black" stroke="none">')
    out.append(f'<text x="{f(lx)}" y="{f(ly)}">Drill (mm)</text>')
    for k, (size, n) in enumerate(sorted(Counter(s for _, _, s in holes(board)).items())):
        y = ly + 3.0 * (k + 1)
        out.append(f'<text x="{f(lx + 6)}" y="{f(y + 0.7)}">{" x ".join(_hole(d) for d in size)}  x {n}</text>')
        out.append(f'<ellipse cx="{f(lx + 2)}" cy="{f(y)}" rx="{f(size[0] / 2)}" ry="{f(size[-1] / 2)}" fill="none" stroke="black" stroke-width="0.15"/>')
    sx, sy = SCALE_AT
    out.append(f'<path d="M{f(sx)} {f(sy - 0.8)}V{f(sy)}H{f(sx + 50)}V{f(sy - 0.8)}" fill="none" stroke="black" stroke-width="0.15"/>')
    out.append(f'<text x="{f(sx + 25)}" y="{f(sy - 1.2)}" text-anchor="middle">50 mm</text>')
    ax, ay = SIDE_AT
    out.append(f'<text x="{f(ax)}" y="{f(ay)}" text-anchor="middle">{SIDE_TEXT}</text>')
    out += ["</g>", "</svg>"]
    return "\n".join(out) + "\n"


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


def _module(board, ref="U2"):
    """The Mini-360's pads (pin name from the symbol, net, position), and the edge its input end lies toward, all read
    off the board: the module is a symmetric rectangle on four corner pads and fits turned half way round."""
    fp = board.FindFootprintByReference(ref)
    names = factory.schematic.pin_names(factory.schematic.load_symbol(stamp_netlist.PARTS[ref].lib_id))
    pads = [(names[p.GetNumber()], p.GetNetname(), _mm(p.GetPosition().x), _mm(p.GetPosition().y)) for p in _pads(fp)]
    ins = [(x, y) for n, _, x, y in pads if n.startswith("IN")]
    outs = [(x, y) for n, _, x, y in pads if n.startswith("OUT")]
    dx = sum(x for x, _ in ins) / len(ins) - sum(x for x, _ in outs) / len(outs)
    dy = sum(y for _, y in ins) / len(ins) - sum(y for _, y in outs) / len(outs)
    edge = ("right" if dx > 0 else "left") if abs(dx) > abs(dy) else ("bottom" if dy > 0 else "top")
    return pads, edge


def _orientation(board, ref="U2"):
    pads, edge = _module(board, ref)
    pins = "  ".join(f"{n} {net} ({x:5.1f}, {y:5.1f})" for n, net, x, y in pads)
    return [f"Mini-360 ({ref}): input end toward the {edge} edge; it fits turned round, and then its ground meets +12V and 3V3", f"  {pins}"]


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
    legs = _legs(board)
    vias = sorted((board.Tracks()[i].Cast() for i in range(len(board.Tracks())) if board.Tracks()[i].Cast().GetClass() == "PCB_VIA"),
                  key=lambda v: (v.GetPosition().x, v.GetPosition().y))
    head = [lay.TITLE["title"], f"Board: {w:.1f} x {h:.1f} mm, two-sided",
            "Positions: mm from the board's top-left corner, seen from the front"]
    sections = [["Drill", *_drills(board)],
                [f"Wire links: {len(vias)} ({_hole(lay.VIA[1])} mm hole, a wire soldered on both sides)",
                 *(f"  ({_mm(v.GetPosition().x):5.1f}, {_mm(v.GetPosition().y):5.1f})  {v.GetNetname()}" for v in vias)],
                [f"Solder on both sides: {len(legs)} legs", *(f"  {ref_pad:<6} ({x:5.1f}, {y:5.1f})  {net}" for ref_pad, net, (x, y) in legs)],
                ["Connectors: pin 1 first, as seen from the front", *_connectors(board)],
                ["Orientation", *_orientation(board)]]
    ins = _insulate(board, lay)
    if ins:
        sections.append(["Mount raised or insulate (bare front copper under the body)",
                         *(f"  {ref}  {', '.join(nets)}" for ref, nets in ins)])
    sections.append([f"Necks: longest {stats['longest']:.1f} mm, {stats['total']:.1f} mm of track under {lay.TRACK:.1f} mm in all"])
    return "\n\n".join("\n".join(part) for part in [head, *sections]) + "\n"
