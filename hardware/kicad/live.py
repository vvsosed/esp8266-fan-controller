#!/usr/bin/env python3
"""Talk to the PCB editor that has the board open, over KiCad's IPC API (kicad-python).

    python3 live.py reload           reload the board file into the editor (File > Revert): after gen.py
    python3 live.py read [REF ...]   print the named parts, or the editor's selection, as PCB_PARTS lines

kicad-python lives in the .venv beside this file, made once with uv on the system Python (the one with pcbnew):
    uv venv --python /usr/bin/python3 --system-site-packages .venv && uv pip install --python .venv/bin/python kicad-python
Run with any Python: when kipy isn't importable, the script re-executes itself with that venv's.

The generator never goes through the API (see CLAUDE.md): this is for seeing a build without clicking, and for carrying a
part nudged in the GUI back into layout.py, which gen.py then rebuilds from. A reload discards unsaved GUI edits.
"""
import os
import sys
from pathlib import Path

CLIENT = "fan-controller-live"       # a client name with a commit left open is blocked until KiCad restarts; keep one for this
VENV_PYTHON = Path(__file__).resolve().parent / ".venv" / "bin" / "python"


def _mm(nm):
    s = ("%.3f" % (nm / 1e6)).rstrip("0").rstrip(".")
    return s if "." in s else s + ".0"


def entry(ref, x_nm, y_nm, degrees):
    """One PCB_PARTS line. KiCad's angle is counter-clockwise like layout.py's, but it reports -90 for 270; a fractional
    angle is kept, since board.py passes the table's value straight to SetOrientationDegrees."""
    rot = round(degrees % 360, 3)
    return '    "%s": (%s, %s, %s),' % (ref, _mm(x_nm), _mm(y_nm), "%d" % rot if rot == int(rot) else ("%.3f" % rot).rstrip("0"))


def board():
    from kipy import KiCad                                   # only here, so the tests run without the venv
    return KiCad(client_name=CLIENT).get_board()


def reload():
    b = board()
    b.revert()
    print("reloaded", b.name)


def read(refs):
    b = board()
    if refs:
        fps = {f.reference_field.text.value: f for f in b.get_footprints()}
        missing = [r for r in refs if r not in fps]
        if missing:
            sys.exit("not on the board: " + " ".join(missing))
        fps = [fps[r] for r in refs]
    else:
        fps = [i for i in b.get_selection() if hasattr(i, "reference_field")]
        if not fps:
            sys.exit("nothing selected in the editor; name the parts instead")
    for f in fps:
        print(entry(f.reference_field.text.value, f.position.x, f.position.y, f.orientation.degrees))


def main(argv):
    try:
        import kipy                                          # noqa: F401
    except ImportError:
        if VENV_PYTHON.exists() and Path(sys.prefix).resolve() != VENV_PYTHON.parents[1].resolve():   # not in it yet: its python is a link to the system one
            os.execv(str(VENV_PYTHON), [str(VENV_PYTHON), str(Path(__file__).resolve())] + argv)
        sys.exit("kicad-python is not installed; make the venv beside live.py as its docstring says")
    if argv[:1] == ["reload"] and len(argv) == 1:
        reload()
    elif argv[:1] == ["read"]:
        read(argv[1:])
    else:
        sys.exit(__doc__.strip())


if __name__ == "__main__":
    main(sys.argv[1:])
