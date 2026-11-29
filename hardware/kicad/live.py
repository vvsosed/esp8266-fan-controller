#!/usr/bin/env python3
"""Talk to the PCB editor that has the board open, over KiCad's IPC API (kicad-python, in ~/.venvs/kicad).

    ~/.venvs/kicad/bin/python live.py reload           reload the board file into the editor (File > Revert): after gen.py
    ~/.venvs/kicad/bin/python live.py read [REF ...]   print the named parts, or the editor's selection, as PCB_PARTS lines

The generator never goes through the API (see CLAUDE.md): this is for seeing a build without clicking, and for carrying a
part nudged in the GUI back into layout.py, which gen.py then rebuilds from. A reload discards unsaved GUI edits.
"""
import sys

CLIENT = "fan-controller-live"       # a client name with a commit left open is blocked until KiCad restarts; keep one for this


def _mm(nm):
    s = ("%.3f" % (nm / 1e6)).rstrip("0").rstrip(".")
    return s if "." in s else s + ".0"


def entry(ref, x_nm, y_nm, degrees):
    """One PCB_PARTS line. KiCad's angle is counter-clockwise like layout.py's, but it reports -90 for 270."""
    return '    "%s": (%s, %s, %d),' % (ref, _mm(x_nm), _mm(y_nm), round(degrees) % 360)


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
    if argv[:1] == ["reload"] and len(argv) == 1:
        reload()
    elif argv[:1] == ["read"]:
        read(argv[1:])
    else:
        sys.exit(__doc__.strip())


if __name__ == "__main__":
    main(sys.argv[1:])
