"""Desk helper: hand the board with only its fixed routes to Freerouting, save its routes as routes_auto.py.

Never run by the generator or CI. `python3 autoroute.py [--passes N]` builds the unrouted board in memory (the
back-only pads exist only there: KiCad's loader would put them on both sides), exports it as a Specctra DSN, runs
Freerouting, imports its session, writes routes_auto.py and then rebuilds and checks the board as the generator does.
"""
import argparse
import importlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import factory              # noqa: F401  (first: puts hardware/kicad on the path)
import pcbnew

import rules
import stamp_board
import stamp_gen
import stamp_layout

HERE = Path(__file__).resolve().parent
FREEROUTING = "freerouting"
# One thread keeps a run repeatable; fan-out would put a via at almost every one-sided pad. Necks are drawn by hand, so
# automatic neck-down, which is ON by default in 2.5.0 and 2.6.0 and thins whole nets, is switched off explicitly.
# via_costs 500 keeps wire links out of the result (see the commit that added it).
FLAGS = ["--router.max_threads=1", "--router.fanout.enabled=false", "--router.automatic_neckdown=false",
         "--gui.enabled=false", "--router.scoring.via_costs=500"]
EDGE_BAND = 0.1         # mm: the band along the board edge. Freerouting keeps its 1.0 mm clearance from a keep-out (measured: bands of 1 mm and
#                         up push copper out to 6.3 mm, 0.5 mm and below leave it 1.8 mm from the edge), so a thin band gives GAP.
NOT_FOUND = "Freerouting not found: install it or put it on the PATH"
HEADER = '"""Freerouting\'s routes for the home-made board, in stamp_layout\'s format: written by autoroute.py, never by hand."""\n'


class Missing(Exception):
    """Freerouting is not on the path."""


def run(dsn, ses, passes=100):
    """Freerouting on `dsn`, its session written to `ses`; returns its log."""
    exe = shutil.which(FREEROUTING)
    if exe is None:
        raise Missing(NOT_FOUND)
    cmd = [exe, "-de", str(dsn), "-do", str(ses), f"--router.autorouter.max_passes={passes}"] + FLAGS
    done = subprocess.run(cmd, capture_output=True, text=True)
    log = done.stdout + done.stderr
    if done.returncode != 0 or not Path(ses).exists():
        raise RuntimeError(f"Freerouting failed (exit {done.returncode}):\n" + "\n".join(log.splitlines()[-20:]))
    return log


def _mm(v):
    return round(pcbnew.ToMM(v), 3)


def _items(board):
    """(wires, vias): {(net, layer, ends, width)} and {(net, (x, y))}, in mm, ends in order."""
    wires, vias = set(), set()
    for i in range(len(board.Tracks())):
        t = board.Tracks()[i].Cast()
        if t.GetClass() == "PCB_VIA":
            vias.add((t.GetNetname(), (_mm(t.GetPosition().x), _mm(t.GetPosition().y))))
        else:
            ends = tuple(sorted(((_mm(p.x), _mm(p.y)) for p in (t.GetStart(), t.GetEnd()))))
            wires.add((t.GetNetname(), board.GetLayerName(t.GetLayer()), ends, _mm(t.GetWidth())))
    return wires, vias


def added(board, fixed):
    """The tracks and vias of `board` that `fixed` lacks: (net, layer, [(x1, y1), (x2, y2)], width) and (net, (x, y))."""
    wires, vias = _items(board)
    have_w, have_v = _items(fixed)
    return (sorted((n, layer, list(ends), w) for n, layer, ends, w in wires - have_w), sorted(vias - have_v))


def lost(board, fixed):
    """The fixed tracks and vias that `board` no longer has unchanged, as lines to print."""
    wires, vias = _items(board)
    have_w, have_v = _items(fixed)
    return [f"fixed track did not come back: {w}" for w in sorted(have_w - wires)] + \
           [f"fixed via did not come back: {v}" for v in sorted(have_v - vias)]


def text(routes, vias):
    """The content of routes_auto.py: sorted, one item per line, so the same routes give the same file."""
    def block(name, items):
        return f"{name} = [\n" + "".join(f"    {item!r},\n" for item in sorted(items)) + "]\n" if items else f"{name} = []\n"
    return HEADER + block("ROUTES", [tuple(r) for r in routes]) + block("VIAS", vias)


def _lock(board):
    """So the session import keeps the hand-drawn routes (and the DSN marks them protected)."""
    for i in range(len(board.Tracks())):
        board.Tracks()[i].Cast().SetLocked(True)


def edge_band(board, width):
    """Rule areas along the board's edge, `width` mm wide, on both copper layers, with no tracks and no vias: the DSN
    carries no copper-to-edge rule, so Freerouting would otherwise route right up to the edge. Only the board handed to
    Freerouting gets them, never the generated one: there KiCad's own edge rule applies. Returns the areas."""
    box = board.GetBoardEdgesBoundingBox()
    w = pcbnew.FromMM(width)
    l, t, r, bt = box.GetLeft(), box.GetTop(), box.GetRight(), box.GetBottom()
    strips = [(l, t, r, t + w), (l, bt - w, r, bt), (l, t, l + w, bt), (r - w, t, r, bt)]
    areas = []
    for k, (x1, y1, x2, y2) in enumerate(strips):
        z = pcbnew.ZONE(board)
        z.SetIsRuleArea(True)
        z.SetDoNotAllowTracks(True)
        z.SetDoNotAllowVias(True)
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowFootprints(False)
        z.SetDoNotAllowZoneFills(False)
        z.SetLayerSet(pcbnew.LSET.AllCuMask(2))
        z.SetZoneName(f"edge {k}")
        o = z.Outline()
        o.NewOutline()
        for x, y in ((x1, y1), (x2, y1), (x2, y2), (x1, y2)):
            o.Append(int(x), int(y))
        board.Add(z)
        areas.append(z)
    return areas


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--passes", type=int, default=100, help="Freerouting's pass limit")
    args = ap.parse_args(argv)
    if shutil.which(FREEROUTING) is None:
        print(NOT_FOUND)
        return 2
    fixed = stamp_board.build(routed=False)
    b = stamp_board.build(routed=False)
    _lock(b)
    edge_band(b, EDGE_BAND)
    with tempfile.TemporaryDirectory() as tmp:
        dsn, ses = Path(tmp) / "board.dsn", Path(tmp) / "board.ses"
        if not pcbnew.ExportSpecctraDSN(b, str(dsn)):
            raise RuntimeError("KiCad could not export the Specctra DSN")
        log = run(dsn, ses, args.passes)
        if not pcbnew.ImportSpecctraSES(b, str(ses)):
            raise RuntimeError("KiCad could not import Freerouting's session")
        print("\n".join(l for l in log.splitlines() if "finished with state" in l or " WARN " in l and "GUI is disabled" not in l))
        for line in lost(b, fixed):
            print(line)
        routes, vias = added(b, fixed)
        (HERE / "routes_auto.py").write_text(text(routes, vias), encoding="utf-8")
        # the layout reads routes_auto when it is imported: read it again, then build as the generator would
        importlib.invalidate_caches()
        importlib.reload(sys.modules["routes_auto"])
        importlib.reload(stamp_layout)
        out = Path(tmp) / "project"
        out.mkdir()
        stamp_gen.write_files(out)
        problems = stamp_gen.check(out)
    count = rules.links(stamp_board.build(), stamp_layout)[1]
    kinds = {}
    for p in problems:
        kinds[p.split()[0].rstrip(":")] = kinds.get(p.split()[0].rstrip(":"), 0) + 1
    print(f"{len(routes)} tracks, {count} wire links; open connections: {kinds.get('open', 0)}; problems: {kinds}")
    print("\n".join(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
