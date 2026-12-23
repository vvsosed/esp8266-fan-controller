"""The stamps' copper: each side's copper as outlines on its stamp's face, written for OpenSCAD as out/copper.scad, and
the two stamp models stamp.scad builds from it.

A stamp goes face down on its side of the board, so its face is that side's copper as seen from that side, turned
over: the front stamp shows the front copper mirrored, the back stamp the back copper as KiCad's canvas draws it.
Face coordinates are millimetres with y up, looking at the relief; the board's are y down, seen from the front.

The copper comes from the board built in memory, never from the saved file: KiCad's loader puts every plated pad
back on both sides, so a front stamp made from the file would print resist around every back-only pad.
"""
import re
import shutil
import struct
import subprocess
from pathlib import Path

import pcbnew

import stamp_layout

HERE = Path(__file__).resolve().parent
SIDES = ("front", "back")
LAYER = {"front": pcbnew.F_Cu, "back": pcbnew.B_Cu}
MAX_ERROR = 0.005       # mm: a curve becomes chords this far inside it at most, so no gap between copper narrows
FIT = 0.01              # mm: how closely an STL's box must match the board outline and the stamp's height
NOT_FOUND = "OpenSCAD not found: install it to build the stamp models"


class Missing(Exception):
    """OpenSCAD is not on the path."""


def to_face(side, x, y):
    """Board millimetres (origin top-left, y down, seen from the front) to the `side` stamp's face (y up)."""
    if side not in SIDES:
        raise ValueError(side)
    w, h = stamp_layout.BOARD
    return (float(w - x if side == "front" else x), float(h - y))


def corner(side):
    """Where the board's top-left corner lies on the face: the base is cut off there on both stamps."""
    return to_face(side, 0, 0)


def _items(board, layer):
    """What has copper on `layer`: its pads, tracks and wire links (vias: a pad on both sides). FlashLayer is KiCad's
    own test, and it leaves out the mounting holes' NPTH pads, which KiCad puts on every copper layer with no copper.
    Rule areas are keep-outs, not copper."""
    fps = board.GetFootprints()
    pads = [p for i in range(len(fps)) for p in (fps[i].Pads()[j] for j in range(len(fps[i].Pads()))) if p.FlashLayer(layer)]
    tracks = [board.Tracks()[i].Cast() for i in range(len(board.Tracks()))]
    return pads + [t for t in tracks if t.IsOnLayer(layer)]


def face(board, side):
    """The merged copper of F.Cu ("front") or B.Cu ("back") in face coordinates (nm), as a SHAPE_POLY_SET. Each pad
    keeps its whole shape: the holes are drilled after etching."""
    layer, poly = LAYER[side], pcbnew.SHAPE_POLY_SET()
    for item in _items(board, layer):
        item.TransformShapeToPolygon(poly, layer, 0, pcbnew.FromMM(MAX_ERROR), pcbnew.ERROR_INSIDE)
    poly.Simplify()
    w, h = (pcbnew.FromMM(v) for v in stamp_layout.BOARD)
    centre = pcbnew.VECTOR2I(w // 2, h // 2)
    poly.Mirror(centre, pcbnew.FLIP_DIRECTION_TOP_BOTTOM)          # y up: (x, H - y)
    if side == "front":
        poly.Mirror(centre, pcbnew.FLIP_DIRECTION_LEFT_RIGHT)      # and turned over: (W - x, H - y)
    return poly


def _n(v):
    """A number rounded to 0.001, without trailing zeros: 100, 61.2."""
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


def _pt(p):
    return f"[{_n(p[0])}, {_n(p[1])}]"


def _chain(c):
    """A closed line chain's points in mm, rounded, with no point repeated next to itself."""
    pts = []
    for k in range(c.PointCount()):
        p = (_n(pcbnew.ToMM(c.CPoint(k).x)), _n(pcbnew.ToMM(c.CPoint(k).y)))
        if not pts or p != pts[-1]:
            pts.append(p)
    while len(pts) > 1 and pts[0] == pts[-1]:
        pts.pop()
    return pts if len(pts) >= 3 else []


def _polygons(poly):
    """One polygon() per outline: its points, the outline's run of indices first, then one run per hole."""
    lines = []
    for i in range(poly.OutlineCount()):
        chains = [_chain(poly.Outline(i))] + [_chain(poly.Hole(i, j)) for j in range(poly.HoleCount(i))]
        if not chains[0]:
            continue
        points, paths, start = [], [], 0
        for c in (c for c in chains if c):
            points += c
            paths.append(f"[for (i = [{start}:{start + len(c) - 1}]) i]")
            start += len(c)
        lines.append("  polygon(points = [" + ", ".join(f"[{x}, {y}]" for x, y in points) + "],\n"
                     "          paths = [" + ", ".join(paths) + "]);")
    return lines


def scad(board):
    """The text of out/copper.scad: the board's size, each face's guide holes and cut corner, and each side's copper
    as a module of polygons."""
    lines = ["// The home-made board's copper on each stamp's face, for stamp.scad: written by relief.py, never by hand.",
             "// Millimetres, y up, looking at the relief. The front stamp is the front copper mirrored.",
             f"BOARD = {_pt(stamp_layout.BOARD)};"]
    for side in SIDES:
        lines.append(f"HOLES_{side.upper()} = [" + ", ".join(_pt(to_face(side, x, y)) for x, y in stamp_layout.HOLES.values()) + "];")
    for side in SIDES:
        lines.append(f"CORNER_{side.upper()} = {_pt(corner(side))};")
    for side in SIDES:
        lines += ["", f"module {side}_copper() {{"] + _polygons(face(board, side)) + ["}"]
    return "\n".join(lines) + "\n"


def write(board, out):
    """out/copper.scad under the project directory `out`; returns its path."""
    path = Path(out) / "out" / "copper.scad"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(scad(board), encoding="utf-8")
    return path


def stl_box(path):
    """(xmin, ymin, zmin, xmax, ymax, zmax) of a binary STL's vertices."""
    data = Path(path).read_bytes()
    (n,) = struct.unpack_from("<I", data, 80)
    if len(data) != 84 + 50 * n:
        raise ValueError(f"{path}: not a binary STL")
    xs, ys, zs = [], [], []
    for t in struct.iter_unpack("<12fH", data[84:]):
        xs += t[3:12:3]
        ys += t[4:12:3]
        zs += t[5:12:3]
    return (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))


def _param(text, name):
    """A number set at the top of stamp.scad, as `name = 3;`."""
    return float(re.search(rf"^{name} = ([\d.]+);", text, re.M).group(1))


def stl(out, side):
    """out/stl/stamp-<side>.stl under the project directory `out`, built by OpenSCAD from stamp.scad and the
    out/copper.scad already there, then checked: its box is the board outline, base + relief high. Raises Missing
    without OpenSCAD. OpenSCAD reads copper.scad beside the model, so stamp.scad is copied into any other `out`."""
    exe = shutil.which("openscad")
    if exe is None:
        raise Missing(NOT_FOUND)
    out = Path(out)
    model = HERE / "stamp.scad"
    if out.resolve() != HERE:
        shutil.copyfile(model, out / model.name)
    path = Path("out", "stl", f"stamp-{side}.stl")
    (out / path).parent.mkdir(parents=True, exist_ok=True)
    done = subprocess.run([exe, "-D", f'side="{side}"', "--export-format", "binstl", "-o", str(path), model.name],
                          cwd=out, capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"OpenSCAD failed on the {side} stamp (exit {done.returncode}):\n" + "\n".join(done.stderr.splitlines()[-20:]))
    text = model.read_text(encoding="utf-8")
    w, h = stamp_layout.BOARD
    want = (0.0, 0.0, 0.0, w, h, _param(text, "base") + _param(text, "relief"))
    box = stl_box(out / path)
    if any(abs(a - b) > FIT for a, b in zip(box, want)):
        raise RuntimeError(f"{out / path}: spans {tuple(round(v, 3) for v in box)}, not {want}")
    return out / path
