"""Toner-transfer prints of the home-made board: out/toner/<side>.pdf and .png, A4 at 1:1, black where copper stays.

`python3 toner.py`, on the desk only. The paper goes face down on the copper, as a stamp does, so each page is that
side's stamp face (relief.face): the front mirrored, the back as KiCad's canvas draws it. The board sits in the middle
of both pages, so the two sheets laid face to face line up on the corner marks.

The sheets are git-ignored, and stamp_gen.write_all() deletes them, so they exist only for the layout they were made
from; a board that fails its checks gets none. The PNG is the PDF rasterised by pdftoppm, one bit per pixel."""
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

import factory              # noqa: F401  (first: puts hardware/kicad on the path)
import pcbnew

import relief
import stamp_board
import stamp_gen
import stamp_layout

HERE = Path(__file__).resolve().parent
PAGE = (210.0, 297.0)
DPI = 1200
DOT = 0.5                   # mm: the bare spot at each hole's centre, etched away to guide the drill
MM = 72 / 25.4
TEXT = {"front": "FRONT copper, mirrored: print at 100 %, toner side down",
        "back": "BACK copper, seen through the board: print at 100 %, toner side down"}
NO_PNG = "pdftoppm not found: no PNGs, only the PDFs"


def _drilled(board, side):
    """Centres of the drilled pads and links that have copper on `side`, on the stamp's face."""
    for item in relief._items(board, relief.LAYER[side]):
        if item.GetClass() == "PCB_VIA" or (item.GetClass() == "PAD" and item.GetDrillSizeX()):
            p = item.GetPosition()
            yield relief.to_face(side, pcbnew.ToMM(p.x), pcbnew.ToMM(p.y))


def _copper(board, side):
    """The copper as PDF paths, one line per merged outline with its holes, filled even-odd. Every chain starts with its
    own `m`: without one, a hole would be joined to the outline's first point and cut a wedge out of the copper."""
    poly, lines = relief.face(board, side), []
    for i in range(poly.OutlineCount()):
        path = []
        for chain in [poly.Outline(i)] + [poly.Hole(i, j) for j in range(poly.HoleCount(i))]:
            pts = [chain.CPoint(k) for k in range(chain.PointCount())]
            path += [f"{pcbnew.ToMM(p.x):.4f} {pcbnew.ToMM(p.y):.4f} {'l' if k else 'm'}" for k, p in enumerate(pts)] + ["h"]
        lines.append(" ".join(path) + " f*")
    return lines


def _dot(x, y, r):
    k = 0.5523 * r          # a circle as four Bezier curves
    curves = [(r, k, k, r, 0, r), (-k, r, -r, k, -r, 0), (-r, -k, -k, -r, 0, -r), (k, -r, r, -k, r, 0)]
    return f"{x + r:.4f} {y:.4f} m " + " ".join(
        " ".join(f"{(y if n % 2 else x) + v:.4f}" for n, v in enumerate(c)) + " c" for c in curves) + " f"


def _marks(side):
    """Crosses in the mounting holes (drilled away), cut marks outside the board, and a 50 mm bar each way, since a
    printer can be off in one direction only."""
    w, h = stamp_layout.BOARD
    lines = []
    for x, y in (relief.to_face(side, *p) for p in stamp_layout.HOLES.values()):
        lines += [(x - 1, y, x + 1, y), (x, y - 1, x, y + 1)]
    for x, sx in ((0, -1), (w, 1)):
        for y, sy in ((0, -1), (h, 1)):
            lines += [(x + sx, y, x + 8 * sx, y), (x, y + sy, x, y + 8 * sy)]
    a, b = w / 2 - 25, h / 2 - 25
    lines += [(a, -15, a + 50, -15), (a, -16, a, -14), (a + 50, -16, a + 50, -14)]
    lines += [(-15, b, -15, b + 50), (-16, b, -14, b), (-16, b + 50, -14, b + 50)]
    return [f"{x1:.4f} {y1:.4f} m {x2:.4f} {y2:.4f} l S" for x1, y1, x2, y2 in lines]


def content(board, side):
    """The page's drawing operators, in millimetres from the board's bottom-left corner on the face, y up."""
    w, h = stamp_layout.BOARD
    text = lambda x, y, s: f"BT /F 3.5 Tf {x:.4f} {y:.4f} Td ({s}) Tj ET"
    return "\n".join([f"{MM:.8f} 0 0 {MM:.8f} {(PAGE[0] - w) / 2 * MM:.8f} {(PAGE[1] - h) / 2 * MM:.8f} cm", "0 g"]
                     + _copper(board, side) + ["1 g"] + [_dot(x, y, DOT / 2) for x, y in _drilled(board, side)]
                     + ["0 g 0.25 w"] + _marks(side)
                     + [text(w / 2 - 50, h + 12, TEXT[side]), text(w / 2 - 5, -20, "50 mm"), text(-28, h / 2 - 1, "50 mm")]) + "\n"


def pdf(board, side):
    """The sheet as the bytes of a one-page PDF, the same on every run."""
    stream = zlib.compress(content(board, side).encode("ascii"))
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE[0] * MM:.4f} {PAGE[1] * MM:.4f}] /Contents 4 0 R "
               "/Resources << /Font << /F 5 0 R >> >> >>".encode(),
               b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(stream) + stream + b"\nendstream",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
               f"<< /Title ({stamp_layout.NAME} {side}, toner transfer 1:1) >>".encode()]
    out, at = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), []
    for n, obj in enumerate(objects, 1):
        at.append(len(out))
        out += b"%d 0 obj\n" % n + obj + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1) + b"".join(b"%010d 00000 n \n" % a for a in at)
    out += b"trailer\n<< /Size %d /Root 1 0 R /Info 6 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


def png(pbm, dpi):
    """A binary PBM (1 = black) as a one-bit grey PNG (0 = black) that carries its resolution."""
    _, size, data = pbm.split(b"\n", 2)
    w, h = map(int, size.split())
    row, ppm = (w + 7) // 8, round(dpi / 0.0254)
    data = data.translate(bytes(255 - v for v in range(256)))
    raw = b"".join(b"\0" + data[k * row:(k + 1) * row] for k in range(h))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 1, 0, 0, 0, 0))
            + chunk(b"pHYs", struct.pack(">IIB", ppm, ppm, 1)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def checked():
    """The problems of the board as the layout has it now: the generator's own checks, run in a scratch folder."""
    with tempfile.TemporaryDirectory() as d:
        stamp_gen.write_files(Path(d))
        return stamp_gen.check(Path(d))


def main(out=HERE):
    folder = Path(out) / "out" / "toner"
    shutil.rmtree(folder, ignore_errors=True)
    problems = checked()
    if problems:
        print("\n".join(problems) + "\nThe board failed its checks: no toner sheets made")
        return 1
    folder.mkdir(parents=True)
    board, exe = stamp_board.build(), shutil.which("pdftoppm")
    for side in relief.SIDES:
        path = folder / f"{side}.pdf"
        path.write_bytes(pdf(board, side))
        print(path)
        if exe:
            pbm = subprocess.run([exe, "-r", str(DPI), "-mono", "-singlefile", str(path)], capture_output=True, check=True).stdout
            path.with_suffix(".png").write_bytes(png(pbm, DPI))
            print(path.with_suffix(".png"))
    if not exe:
        print(NO_PNG)
    return 0


if __name__ == "__main__":
    sys.exit(main())
