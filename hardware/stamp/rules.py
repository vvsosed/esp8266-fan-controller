"""The rules KiCad's DRC cannot express, checked on the board in memory (never on a reloaded file: the loader
puts back-only pads on the front again).

Each check returns readable problems. Tracks under TRACK are "necks": they leave a narrow pad, so the 1 mm
stamp gap still fits, and widen to TRACK within NECK_MAX.
"""
import heapq
import math

import pcbnew

import stamp_board

JOIN = 0.01                 # mm: track ends this close touch
TOL = 0.001                 # mm: sizes compare to this


def _mm(v):
    return pcbnew.ToMM(v)


def _pt(p):
    return (_mm(p.x), _mm(p.y))


def _tracks(board):
    """(wires, vias): a wire is (net, layer, (x1, y1), (x2, y2), width), in mm."""
    wires, vias = [], []
    for i in range(len(board.Tracks())):
        t = board.Tracks()[i].Cast()
        if t.GetClass() == "PCB_VIA":
            vias.append(t)
        else:
            wires.append((t.GetNetname(), t.GetLayer(), _pt(t.GetStart()), _pt(t.GetEnd()), _mm(t.GetWidth())))
    return wires, vias


def _side(pad):
    try:
        s = pad.GetSize(pcbnew.PADSTACK.ALL_LAYERS)
    except (TypeError, AttributeError):
        s = pad.GetSize()
    return min(_mm(s.x), _mm(s.y))


def _all_pads(board):
    fps = board.GetFootprints()
    return [(fps[i], fps[i].Pads()[j]) for i in range(len(fps)) for j in range(len(fps[i].Pads()))]


def _where(p):
    return f"({p[0]:.2f}, {p[1]:.2f})"


def _walk(wires, seeds):
    """Distance along `wires` to each wire end from the seeds, a list of (end, distance): Dijkstra, where a wire joins its
    two ends at its length and touching ends join at 0. End k of wire w is 2w + k."""
    point = lambda e: wires[e // 2][2 + e % 2]
    dist = {}
    heap = list(seeds)
    heap = [(d, e) for e, d in heap]
    heapq.heapify(heap)
    while heap:
        d, e = heapq.heappop(heap)
        if e in dist:
            continue
        dist[e] = d
        heapq.heappush(heap, (d + math.dist(wires[e // 2][2], wires[e // 2][3]), e ^ 1))
        for o in range(2 * len(wires)):
            if o not in dist and math.dist(point(e), point(o)) <= JOIN:
                heapq.heappush(heap, (d, o))
    return dist


def necks(board, lay):
    """Every track under TRACK must, through touching tracks under TRACK of its net and layer, reach a pad of its net whose
    narrow side is under TRACK, be at least that wide, and end within NECK_MAX of the pad's centre."""
    wires, _ = _tracks(board)
    thin = [w for w in wires if w[4] < lay.TRACK - TOL]
    pads = [(fp, p) for fp, p in _all_pads(board) if p.IsOnCopperLayer() and _side(p) < lay.TRACK - TOL]
    reach = {}                                 # thin wire -> how far its far end is from the nearest pad that allows it
    why = {}                                   # thin wire -> the most telling reason it failed, (rank, text)
    for net, layer in {(w[0], w[1]) for w in thin}:
        idx = [n for n, w in enumerate(thin) if w[0] == net and w[1] == layer]
        sub = [thin[n] for n in idx]
        for fp, p in pads:
            if p.GetNetname() != net or not p.IsOnLayer(layer):
                continue
            centre, side, ref = _pt(p.GetPosition()), _side(p), f"{fp.GetReference()}.{p.GetNumber()}"
            seeds = [(2 * k + e, math.dist(centre, sub[k][2 + e])) for k in range(len(sub)) for e in (0, 1)
                     if p.HitTest(pcbnew.VECTOR2I(pcbnew.FromMM(sub[k][2 + e][0]), pcbnew.FromMM(sub[k][2 + e][1])))]
            dist = _walk(sub, seeds) if seeds else {}
            for k, n in enumerate(idx):
                if 2 * k not in dist:
                    continue
                far = max(dist[2 * k], dist[2 * k + 1])
                if sub[k][4] < side - TOL:
                    note = (1, f"thinner than {ref}'s {side:.1f} mm side")
                elif far > lay.NECK_MAX + TOL:
                    note = (2, f"{far:.1f} mm from {ref}, over {lay.NECK_MAX:.1f}")
                else:
                    reach[n] = min(far, reach.get(n, far))
                    continue
                why[n] = min(note, why.get(n, note))
    problems, longest, total = [], 0.0, 0.0
    for n, w in enumerate(thin):
        if n in reach:
            longest, total = max(longest, reach[n]), total + math.dist(w[2], w[3])
        else:
            problems.append(f"neck {w[4]:.1f} mm {pcbnew.LayerName(w[1])} {w[0] or '(no net)'} {_where(w[2])}-{_where(w[3])}: "
                            + (why[n][1] if n in why else "reaches no narrow pad of its net"))
    return problems, {"longest": longest, "total": total}


def features(board, lay):
    """A track or copper pad side under MIN_FEATURE, a via that is not VIA."""
    wires, vias = _tracks(board)
    problems = [f"track {w[4]:.2f} mm {w[0] or '(no net)'} at {_where(w[2])} is under {lay.MIN_FEATURE} mm"
                for w in wires if w[4] < lay.MIN_FEATURE - TOL]
    for fp, p in _all_pads(board):
        if p.IsOnCopperLayer() and _side(p) < lay.MIN_FEATURE - TOL:
            problems.append(f"pad {fp.GetReference()}.{p.GetNumber()} side {_side(p):.2f} mm at {_where(_pt(p.GetPosition()))} "
                            f"is under {lay.MIN_FEATURE} mm")
    for v in vias:
        size, drill = _mm(v.GetWidth(pcbnew.F_Cu)), _mm(v.GetDrillValue())
        if abs(size - lay.VIA[0]) > TOL or abs(drill - lay.VIA[1]) > TOL:
            problems.append(f"via {size:.2f}/{drill:.2f} mm at {_where(_pt(v.GetPosition()))} is not {lay.VIA[0]}/{lay.VIA[1]}")
    return problems


def back_only(board, lay):
    """A BACK_ONLY pad that has copper on the front."""
    return [f"{spec} pad {p.GetNumber()} has copper on F.Cu" for spec in lay.BACK_ONLY
            for p in stamp_board.pads(board, spec) if p.IsOnLayer(pcbnew.F_Cu)]


def links(board, lay):
    """The wire-link (via) count, and a problem when LINK_CEILING is set and exceeded."""
    n = len(_tracks(board)[1])
    over = lay.LINK_CEILING is not None and n > lay.LINK_CEILING
    return ([f"{n} wire links, over the ceiling of {lay.LINK_CEILING}"] if over else []), n


def holes(board, lay):
    """A copper pad of another part with any point within HOLE_CLEAR of a mounting hole's centre."""
    problems = []
    for fp, p in _all_pads(board):
        if fp.GetReference() in lay.HOLES or not p.IsOnCopperLayer():
            continue
        for ref, (x, y) in lay.HOLES.items():
            centre = pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
            for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
                if p.IsOnLayer(layer) and p.GetEffectiveShape(layer).Collide(centre, pcbnew.FromMM(lay.HOLE_CLEAR)):
                    problems.append(f"pad {fp.GetReference()}.{p.GetNumber()} is within {lay.HOLE_CLEAR} mm of {ref}'s centre "
                                    f"on {pcbnew.LayerName(layer)}")
                    break
    return problems


def check(board, lay):
    return necks(board, lay)[0] + features(board, lay) + back_only(board, lay) + links(board, lay)[0] + holes(board, lay)
