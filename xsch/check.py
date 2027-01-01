"""Checks on a drawn sheet.

  auto_named_nets   a netlist's top level (and optionally its subcircuits) has no netN names
  overlaps          estimated collisions between texts, instance bodies and wires
  style             how the sheet is drawn, which no netlist shows: a pin whose wire does not
                    continue its lead, four wires meeting in one point, a text that runs past
                    the drawing's right edge

The overlap check uses estimated text extents (see geom); it finds candidates for the render
to judge, it does not replace the look. The style check reads pin leads from the symbols and
uses the same text estimate for the right edge.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import geom, netlist, schfile


def auto_named_nets(deck: netlist.Deck, include_subckts: bool = False) -> dict[str, list[str]]:
    out = {"top": netlist.auto_nets(deck.top, deck.noconn)}
    if include_subckts:
        for s in deck.subckts:
            out[s.name] = netlist.auto_nets(s.elements, s.noconn)
    return {k: v for k, v in out.items() if v}


@dataclass
class Item:
    kind: str      # text | inst | itext (a symbol's own text) | wire
    label: str
    box: geom.BBox
    owner: str = ""   # instance name for inst/itext


def _wire_box(x1, y1, x2, y2) -> geom.BBox:
    return min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)


def sheet_items(recs: list[schfile.Rec], cache: geom.SymbolCache) -> list[Item]:
    items: list[Item] = []
    for r in recs:
        if r.kind == "T":
            x, y = r.xy
            items.append(Item("text", r.text.split("\n")[0][:40],
                              geom.text_bbox(r.text, x, y, r.rot, r.flip, r.size, *geom.centred(r.attrs))))
        elif r.kind == "N":
            x1, y1, x2, y2 = r.coords
            items.append(Item("wire", f"wire ({x1:g},{y1:g})-({x2:g},{y2:g})", _wire_box(x1, y1, x2, y2)))
    for p in geom.placed_instances(recs, cache):
        b = p.bbox()
        if b is not None:
            items.append(Item("inst", p.name or p.rec.symref, b, p.name))
        for shown, tb in p.text_boxes():
            items.append(Item("itext", f"{p.name or p.rec.symref}:{shown.split(chr(10))[0][:30]}", tb, p.name))
    return items


def overlaps(recs: list[schfile.Rec], cache: geom.SymbolCache, slack: float = 0.0) -> list[tuple[Item, Item]]:
    """Pairs that overlap and should not: text vs text, text vs instance body, text vs wire, body vs body.
    Not reported: a text of an instance against its own body or own texts; wires against anything
    but texts (wires meet instances and each other by design)."""
    items = sheet_items(recs, cache)
    out = []
    for i in range(len(items)):
        a = items[i]
        for j in range(i + 1, len(items)):
            b = items[j]
            kinds = {a.kind, b.kind}
            if kinds == {"wire"} or ("wire" in kinds and "inst" in kinds):
                continue
            if a.owner and a.owner == b.owner:
                continue
            if "wire" in kinds:
                # a wire against a text: only if the wire passes through the text box (not merely touches its edge)
                w, t = (a, b) if a.kind == "wire" else (b, a)
                if not geom.bbox_overlap(w.box, t.box, slack=0.0):
                    continue
                # a lab_pin/lab_wire text starts at its own wire: skip when the wire ends at the text box edge
                if _touches_edge_only(w.box, t.box):
                    continue
                out.append((a, b))
                continue
            if geom.bbox_overlap(a.box, b.box, slack):
                out.append((a, b))
    return out


def _touches_edge_only(w: geom.BBox, t: geom.BBox) -> bool:
    """True when the wire box only touches the text box along a border (an end lands on the edge)."""
    return (w[2] <= t[0] + 1e-9 or w[0] >= t[2] - 1e-9 or w[3] <= t[1] + 1e-9 or w[1] >= t[3] - 1e-9)


def overlap_report(pairs: list[tuple[Item, Item]]) -> str:
    if not pairs:
        return "no overlaps found (estimated text extents; confirm with a render)"
    lines = [f"{len(pairs)} overlap candidate(s) (estimated text extents; confirm with a render):"]
    for a, b in pairs:
        lines.append(f"  {a.kind} [{a.label}] with {b.kind} [{b.label}] near ({a.box[0]:g},{a.box[1]:g})")
    return "\n".join(lines)


# ------------------------------------------------------------------------------ style
# symbols whose one pin is where a name is attached, not a lead a wire should continue
NOT_A_LEAD = frozenset("ipin opin iopin label show_label bus_tap noconn probe".split())
EDGE_SLACK = 0.02     # a text may pass the right edge by this share of its width (at least 10 units): the width is an estimate


_SIDE = {"up": "top", "down": "bottom", "left": "left", "right": "right"}
_FROM = {"up": "above", "down": "below", "left": "the left", "right": "the right"}
_LEAVE = {"up": "upwards", "down": "downwards", "left": "to the left", "right": "to the right"}
_ACROSS = {"up": {"left", "right"}, "down": {"left", "right"}, "left": {"up", "down"}, "right": {"up", "down"}}


def _ways(wires: list[tuple[float, float, float, float]], x: float, y: float) -> set[str]:
    """The directions in which wires leave the point: left, right, up, down."""
    d = set()
    for x1, y1, x2, y2 in wires:
        if y1 == y2 == y and min(x1, x2) <= x <= max(x1, x2):
            if min(x1, x2) < x:
                d.add("left")
            if max(x1, x2) > x:
                d.add("right")
        if x1 == x2 == x and min(y1, y2) <= y <= max(y1, y2):
            if min(y1, y2) < y:
                d.add("up")
            if max(y1, y2) > y:
                d.add("down")
    return d


def extent(recs: list[schfile.Rec], cache: geom.SymbolCache) -> geom.BBox | None:
    """The drawing: the box of its pins and wire ends (what Sheet.notes takes as `box`)."""
    pts = [p for r in recs if r.kind == "N" for p in ((r.coords[0], r.coords[1]), (r.coords[2], r.coords[3]))]
    for p in geom.placed_instances(recs, cache):
        pts += list(p.pins().values())
    return geom.bbox_of(pts) if pts else None


def right_edge(recs: list[schfile.Rec], cache: geom.SymbolCache) -> float | None:
    """The x of the drawing's rightmost pin or wire end: where the schematic ends."""
    box = extent(recs, cache)
    return box[2] if box else None


def style(recs: list[schfile.Rec], cache: geom.SymbolCache) -> list[str]:
    """Findings on how the sheet is drawn (CONVENTIONS.md: Wires versus labels, Sheet layout).

    A wire leaves a pin the way the pin's lead points: a pin on the top of a device is reached
    from above, one on the bottom from below, one on the left from the left, one on the right
    from the right, and the wire turns afterwards. Reported is a pin with a wire on it and none
    in that direction. Not reported: a wire that passes straight over the pin (a device hanging
    on a rail: lead and rail make a T), and a strap to another pin of the same device (a body
    tied to its source along the device's own line).
    Four wires meeting in one point read as a crossing: two T junctions say what is connected.
    A text does not run past the drawing's right edge: the schematic is what the reader came
    for, and everything else on the page defers to it. A text centred on a point of the
    drawing (the current over the last leg) is left alone, and so is one that stands wholly
    beside the drawing (the notes of a narrow sheet)."""
    out: list[str] = []
    wires = [r.coords for r in recs if r.kind == "N"]
    placed = geom.placed_instances(recs, cache)
    for p in placed:
        if p.symbol is None or p.symbol.attrs.get("type") in NOT_A_LEAD:
            continue
        own = set(p.pins().values())
        for pin, (x, y) in p.pins().items():
            way = p.lead(pin)
            ways = _ways(wires, x, y)
            if way is None or not ways or way in ways:
                continue
            if ways == _ACROSS[way]:                      # the wire passes over the pin: a T with the lead
                continue
            ends = [(w[2], w[3]) if (w[0], w[1]) == (x, y) else (w[0], w[1]) for w in wires
                    if (x, y) in ((w[0], w[1]), (w[2], w[3]))]
            if ends and all(e in own for e in ends) and len(ends) == len(ways):     # a strap to its own pin
                continue
            out.append(f"{p.name}.{pin} at ({x:g},{y:g}) is on the {_SIDE[way]} of the device and its wire arrives from "
                       f"{' and '.join(_FROM[w] for w in sorted(ways))}: leave the pin {_LEAVE[way]}, then turn")
    ends = sorted({(w[0], w[1]) for w in wires} | {(w[2], w[3]) for w in wires})
    for x, y in ends:
        if len(_ways(wires, x, y)) == 4:
            out.append(f"four wires meet at ({x:g},{y:g}), which reads as a crossing: move one branch along "
                       "the trunk so that two T junctions show")
    edge = right_edge(recs, cache)
    if edge is not None:
        for r in recs:
            if r.kind != "T":
                continue
            x, y = r.xy
            box = geom.text_bbox(r.text, x, y, r.rot, r.flip, r.size, *geom.centred(r.attrs))
            end = box[2]
            if geom.centred(r.attrs)[0] and x <= edge:      # centred on something in the drawing: a leg's current
                continue
            if box[0] >= edge:                              # it stands beside the drawing: a narrow sheet's notes
                continue
            if end > edge + max(10.0, EDGE_SLACK * (box[2] - box[0])):
                shown = r.text.split("\n")[0]
                out.append(f"text \"{shown[:32]}{'...' if len(shown) > 32 else ''}\" ends at x = {end:.0f}, "
                           f"{end - edge:.0f} past the drawing's right edge ({edge:g}): wrap it there")
    return out


def style_report(found: list[str]) -> str:
    if not found:
        return "no style findings (text widths are estimates; confirm with a render)"
    return "\n".join([f"{len(found)} style finding(s):"] + ["  " + f for f in found])
