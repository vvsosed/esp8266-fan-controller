#!/usr/bin/env python3
"""Regenerate into a temporary directory and say how each committed file differs from what gen.py writes today.

    python3 diffout.py          (the CI job runs it when test_gen finds a stale file, so the log shows the why)
    python3 diffout.py stamp    the same for the home-made board in hardware/stamp, against what stamp_gen.py writes

Text files get a unified diff, the Gerber zip a diff per member (Gerber and Excellon are text too), binaries their
sizes and the first differing offset. Under CI (GitHub sets CI=true) the renders are left out, as test_gen leaves them out
there: the runner rasterises them differently.
"""
import difflib
import io
import os
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gen                                                   # noqa: E402


def text_diff(name, a, b, limit=40):
    lines = list(difflib.unified_diff(a.decode("utf-8", "replace").splitlines(), b.decode("utf-8", "replace").splitlines(),
                                      "committed/" + name, "fresh/" + name, lineterm="", n=1))
    print("\n".join(lines[:limit]) + ("\n..." if len(lines) > limit else ""))


def binary_diff(name, a, b):
    first = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    print(f"{name}: committed {len(a)} B, fresh {len(b)} B, first difference at byte {first}")


def zip_diff(name, a, b):
    za, zb = zipfile.ZipFile(io.BytesIO(a)), zipfile.ZipFile(io.BytesIO(b))
    na, nb = set(za.namelist()), set(zb.namelist())
    for n in sorted(na ^ nb):
        print(f"{name}: {n} only in {'committed' if n in na else 'fresh'}")
    for n in sorted(na & nb):
        x, y = za.read(n), zb.read(n)
        if x != y:
            print(f"-- {name}/{n}")
            text_diff(n, x, y, 20)


def project(which):
    """(directory, write_all, project file names) of the factory board, or of the home-made one for "stamp"."""
    if which == "stamp":
        stamp = HERE.parent / "stamp"
        sys.path.insert(0, str(stamp))
        import stamp_gen
        return stamp, stamp_gen.write_all, stamp_gen.FILES
    return HERE, gen.write_all, ("fan_controller.kicad_sch", "fan_controller.kicad_pcb", "fan_controller.kicad_pro")


def main(argv):
    if argv not in ([], ["stamp"]):
        sys.exit("usage: diffout.py [stamp]")
    here, write_all, names = project(argv[0] if argv else "factory")
    fresh = Path(tempfile.mkdtemp())
    write_all(fresh)
    files = [Path(n) for n in names]
    files += sorted(p.relative_to(fresh) for p in (fresh / "out").iterdir() if p.is_file())
    same = True
    for rel in files:
        if rel.suffix == ".png" and os.environ.get("CI") == "true":
            continue
        if not (here / rel).is_file():
            same = False
            print(f"== {rel}: not committed")
            continue
        a, b = (here / rel).read_bytes(), (fresh / rel).read_bytes()
        if a == b:
            continue
        same = False
        print(f"== {rel}")
        if rel.suffix == ".zip":
            zip_diff(str(rel), a, b)
        elif rel.suffix in (".txt", ".csv", ".svg", ".drl", ".scad", ".kicad_sch", ".kicad_pcb", ".kicad_pro"):
            text_diff(str(rel), a, b)
        else:
            binary_diff(str(rel), a, b)
    if same:
        print("everything current")


if __name__ == "__main__":
    main(sys.argv[1:])
