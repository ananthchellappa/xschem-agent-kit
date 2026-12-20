"""Drawn connectivity: which pins a sheet's wires and labels join, read without xschem.

xschem's rules, as far as a sheet written by this kit needs them:
  - two wires join when an end of one lies on the other (a T or a corner); wires that only cross
    do not;
  - a pin joins every wire it lies on, at an end or along it, and every pin at the same point;
  - labels and port pins (devices/lab_pin, lab_wire, ipin, opin, iopin) name the net at their
    one pin; nets of one name are one net.
Buses, global labels inside symbols and anything hierarchical are not read. The placer uses this
to check its own drawing against the description; the netlist xschem writes stays the verdict.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import geom, schfile

LABEL_TYPES = ("label", "ipin", "opin", "iopin")
Seg = tuple[float, float, float, float]


def on_seg(px: float, py: float, s: Seg, eps: float = 1e-6) -> bool:
    """Whether the point lies on the segment, ends included."""
    x1, y1, x2, y2 = s
    if abs((x2 - x1) * (py - y1) - (y2 - y1) * (px - x1)) > eps:
        return False
    return min(x1, x2) - eps <= px <= max(x1, x2) + eps and min(y1, y2) - eps <= py <= max(y1, y2) + eps


def wires_join(a: Seg, b: Seg) -> bool:
    return (on_seg(a[0], a[1], b) or on_seg(a[2], a[3], b) or on_seg(b[0], b[1], a) or on_seg(b[2], b[3], a))


class _Sets:
    def __init__(self):
        self.up: dict = {}

    def find(self, a):
        self.up.setdefault(a, a)
        while self.up[a] != a:
            self.up[a] = self.up[self.up[a]]
            a = self.up[a]
        return a

    def join(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.up[ra] = rb


@dataclass
class Drawn:
    net: dict[tuple[str, str], object] = field(default_factory=dict)   # (instance, pin) -> net id
    names: dict[object, set[str]] = field(default_factory=dict)        # net id -> label names on it
    missing: set[str] = field(default_factory=set)                     # symbols not found


def extract(recs: list[schfile.Rec], cache: geom.SymbolCache) -> Drawn:
    sets = _Sets()
    segs: list[Seg] = [tuple(r.coords) for r in recs if r.kind == "N"]
    for i, a in enumerate(segs):
        sets.find(("w", i))
        for j in range(i):
            if wires_join(a, segs[j]):
                sets.join(("w", i), ("w", j))
    out = Drawn()
    pins: list[tuple[str, str, tuple[float, float]]] = []
    labels: list[tuple[str, tuple[float, float]]] = []
    for p in geom.placed_instances(recs, cache):
        if p.symbol is None:
            out.missing.add(p.rec.symref)
            continue
        if p.symbol.attrs.get("type") in LABEL_TYPES:
            for xy in p.pins().values():
                labels.append((p.rec.attrs.get("lab", ""), xy))
        else:
            pins += [(p.name, pin, xy) for pin, xy in p.pins().items()]
    for _, _, xy in pins:
        pt = ("p", round(xy[0], 3), round(xy[1], 3))
        sets.find(pt)
    for kind_xy in [xy for _, _, xy in pins] + [xy for _, xy in labels]:
        pt = ("p", round(kind_xy[0], 3), round(kind_xy[1], 3))
        for i, s in enumerate(segs):
            if on_seg(kind_xy[0], kind_xy[1], s):
                sets.join(pt, ("w", i))
    for lab, xy in labels:
        sets.join(("p", round(xy[0], 3), round(xy[1], 3)), ("n", lab))
    for lab, xy in labels:
        out.names.setdefault(sets.find(("n", lab)), set()).add(lab)
    for inst, pin, xy in pins:
        out.net[(inst, pin)] = sets.find(("p", round(xy[0], 3), round(xy[1], 3)))
    return out


def differences(drawn: Drawn, expected: dict[tuple[str, str], str]) -> dict[str, str]:
    """{net: what is wrong with it} for a description {(instance, pin): net}; empty when the
    drawing joins exactly the pins the description joins and every net carries its own name."""
    bad: dict[str, str] = {}
    of_root: dict[object, str] = {}
    root_of: dict[str, object] = {}
    for key, net in expected.items():
        if key not in drawn.net:
            bad[net] = f"{key[0]} has no pin {key[1]} on the sheet"
            continue
        r = drawn.net[key]
        if of_root.setdefault(r, net) != net:
            bad[net] = f"joined to {of_root[r]}"
            bad.setdefault(of_root[r], f"joined to {net}")
        if root_of.setdefault(net, r) != r:
            bad.setdefault(net, f"open: {key[0]}.{key[1]} is not on it")
    for net, r in root_of.items():
        names = drawn.names.get(r, set())
        if not names:
            bad.setdefault(net, "has no name on the sheet (xschem would call it net<N>)")
        elif names != {net}:
            bad.setdefault(net, "carries the name " + " and ".join(sorted(names - {net}) or sorted(names)))
    return bad
