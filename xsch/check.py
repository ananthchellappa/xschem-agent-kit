"""Checks on a drawn sheet.

  auto_named_nets   a netlist's top level (and optionally its subcircuits) has no netN names
  overlaps          estimated collisions between texts, instance bodies and wires

The overlap check uses estimated text extents (see geom); it finds candidates for the render
to judge, it does not replace the look.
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
            items.append(Item("text", r.text.split("\n")[0][:40], geom.text_bbox(r.text, x, y, r.rot, r.flip, r.size)))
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
