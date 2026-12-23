"""The home-made board's circuit: the factory netlist, with plain mounting holes and the module without its flash pins.

The holes lose their ground pads: this board has no ground pour for the screws to tie down, and no copper
within 3.5 mm of a hole. Everything else is the factory's, so a circuit change in docs/board/data.py
reaches both boards.
"""
from dataclasses import replace

import factory
import make_module

Part = factory.netlist.Part
MODULE = f"stamp:{make_module.NAME}"


def _part(p):
    if p.ref == "U1":
        return replace(p, lib_id=MODULE, footprint=MODULE, pins={k: v for k, v in p.pins.items() if k not in make_module.FLASH})
    if p.ref.startswith("H"):
        return Part(p.ref, "Mechanical:MountingHole", "MountingHole:MountingHole_3.2mm_M3", "M3", {})
    return p


def _nets(parts):
    nets = {}
    for p in parts.values():
        for number, net in p.pins.items():
            if net is not None:
                nets.setdefault(net, set()).add((p.ref, number))
    return nets


PARTS = {ref: _part(p) for ref, p in factory.netlist.PARTS.items()}
NETS = _nets(PARTS)
