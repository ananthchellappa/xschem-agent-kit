"""Symbol geometry: where an instance's pins land, how big it is, where its texts are.

Everything is read from the .sym files at run time; nothing about a symbol is memorised.

Rotation (xschem's ROTATION macro, symbol-local point (x, y) to an offset from the instance
origin): flip mirrors x first, then rot turns by 90-degree steps:
    rot 0: ( fx,  y)     rot 1: (-y,  fx)     rot 2: (-fx, -y)     rot 3: ( y, -fx)
with fx = -x if flip else x. So a vertical two-pin device (pins at (0,-30) and (0,30)) placed
with rot 1 has its first pin at (+30, 0) and with rot 3 at (-30, 0).

Text extents are estimates. xschem-claude draws text through Cairo in the system's sans-serif
font, 52 drawing units per em at size 1, so a line is as wide as its characters' advance
widths add up to and as tall as the font's ascent and descent. The table below holds the
advance widths of DejaVu Sans, which is what "Sans-Serif" resolves to on most Linux systems.
Measured on xschem-claude (`xschem get bbox_selected` of fourteen texts, sizes 0.2 to 1): the
width is within 0.2 % when zoomed in and within about 3 % at the zoom of a whole-sheet render,
where glyph advances are rounded to pixels; a line is 60.5 units per unit of size, and so is
the pitch of a multi-line text. The table is built in, not read from the machine's font, so
that a generator writes the same file everywhere. On a machine whose sans-serif is another
font the widths are off by a few percent: the estimate finds candidates, the render judges.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from . import schfile

EM = 52.0             # drawing units per em per unit of text size
LINE_HEIGHT = 60.5    # per line per unit size (ascent + descent of the font)
LINE_PITCH = 60.5     # between the lines of a multi-line text
# advance widths of chr(32) .. chr(126) in thousandths of an em (DejaVu Sans, from its hmtx table)
_ADVANCE = [int(v) for v in """
 318  401  460  838  636  950  780  275  390  390  500  838  318  361  318  337
 636  636  636  636  636  636  636  636  636  636  337  337  838  838  838  531
1000  684  686  698  770  632  575  775  752  295  295  656  557  863  748  787
 603  787  695  635  611  732  684  989  685  611  685  390  337  390  838  500
 500  613  635  550  635  615  352  635  634  278  278  579  278  974  634  612
 635  635  411  521  392  634  592  818  592  592  525  636  337  636  838
""".split()]
_OTHER = 600          # a character outside the table

BBox = tuple[float, float, float, float]   # x1, y1, x2, y2 with x1 <= x2, y1 <= y2


WAYS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}     # y grows downwards


def turned(way: str | None, rot: int, flip: int) -> str | None:
    """A direction of the symbol as an instance with this rotation and flip shows it."""
    if way is None:
        return None
    v = rotate(*WAYS[way], rot, flip)
    return next(k for k, w in WAYS.items() if w == v)


def rotate(x: float, y: float, rot: int, flip: int) -> tuple[float, float]:
    fx = -x if flip else x
    rot %= 4
    if rot == 0:
        return fx, y
    if rot == 1:
        return -y, fx
    if rot == 2:
        return -fx, -y
    return y, -fx


def place(x: float, y: float, inst_x: float, inst_y: float, rot: int, flip: int) -> tuple[float, float]:
    dx, dy = rotate(x, y, rot, flip)
    return inst_x + dx, inst_y + dy


def bbox_of(points) -> BBox:
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def bbox_union(a: BBox | None, b: BBox | None) -> BBox | None:
    if a is None:
        return b
    if b is None:
        return a
    return min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])


def bbox_overlap(a: BBox, b: BBox, slack: float = 0.0) -> bool:
    return not (a[2] + slack <= b[0] or b[2] + slack <= a[0] or a[3] + slack <= b[1] or b[3] + slack <= a[1])


def text_width(text: str, size: float = 0.25) -> float:
    """Estimated width of a text in drawing units: its widest line."""
    return max(sum(_ADVANCE[ord(c) - 32] if 32 <= ord(c) < 127 else _OTHER for c in ln)
               for ln in text.split("\n")) * EM * size / 1000


def wrap(text: str, limit: float, size: float = 0.25) -> list[str]:
    """The text as lines no wider than limit, broken at spaces and filled from the first line on.
    A text that already holds line breaks keeps them: its author chose them. A word wider than
    limit stands alone on its line."""
    if "\n" in text:
        return text.split("\n")
    lines, cur = [], ""
    for word in text.split(" "):
        trial = word if not cur else cur + " " + word
        if cur and text_width(trial, size) > limit:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    return lines + [cur] if cur or not lines else lines


def text_bbox(text: str, x: float, y: float, rot: int, flip: int, size: float,
              hcenter: bool = False, vcenter: bool = False) -> BBox:
    """Estimated extent of a T record or a symbol text. Anchor: top-left of the text block for
    rot 0 flip 0; flip 1 anchors at the right end; rot turns the block about the anchor.
    hcenter and vcenter (the text's attributes of that name) centre the block on the anchor."""
    lines = text.split("\n") or [""]
    w = text_width(text, size)
    h = (LINE_HEIGHT + LINE_PITCH * (len(lines) - 1)) * size
    # local box with the anchor at the origin; xschem draws text downward from the anchor
    x0 = -w / 2 if hcenter else 0
    y0 = -h / 2 if vcenter else 0
    corners = [(x0, y0), (x0 + w, y0), (x0, y0 + h), (x0 + w, y0 + h)]
    pts = [place(cx, cy, x, y, rot, flip) for cx, cy in corners]
    return bbox_of(pts)


def centred(attrs: dict[str, str]) -> tuple[bool, bool]:
    """(hcenter, vcenter) of a text's attributes."""
    return attrs.get("hcenter") == "true", attrs.get("vcenter") == "true"


@dataclass
class Pin:
    name: str
    dir: str
    x: float
    y: float


@dataclass
class Symbol:
    path: str
    pins: list[Pin] = field(default_factory=list)
    graphics: BBox | None = None            # lines, boxes, polygons, arcs (no texts)
    segments: list[tuple[float, float, float, float]] = field(default_factory=list)   # lines and polygon edges
    texts: list[tuple[str, float, float, int, int, float, dict]] = field(default_factory=list)  # text, x, y, rot, flip, size, attrs
    attrs: dict[str, str] = field(default_factory=dict)   # the K block: type, format, template

    @property
    def template(self) -> dict[str, str]:
        """The template's defaults. A default that is itself quoted (ad=\\"expr(...)\\") is one value."""
        return schfile.parse_attrs(self.attrs.get("template", "").replace('\\"', '"'))

    def pin(self, name: str) -> Pin:
        for p in self.pins:
            if p.name == name:
                return p
        raise KeyError(f"{os.path.basename(self.path)} has no pin {name!r}; pins: {[p.name for p in self.pins]}")

    def lead(self, name: str) -> str | None:
        """Which way a pin's lead points, away from the symbol, as the symbol is drawn: "up",
        "down", "left" or "right"; None when the symbol does not say. A wire leaves the pin that
        way. It is read from the drawing: the straight line that ends on the pin points from its
        other end to the pin; without one, the edge of the symbol's box the pin stands on; at a
        corner of the box or inside it, where the pin lies from the origin."""
        p = self.pin(name)
        ways = set()
        for x1, y1, x2, y2 in self.segments:
            for ax, ay, bx, by in ((x1, y1, x2, y2), (x2, y2, x1, y1)):
                if abs(ax - p.x) < 1e-6 and abs(ay - p.y) < 1e-6 and (ax, ay) != (bx, by):
                    ways.add(("up" if ay < by else "down") if ax == bx else
                             ("left" if ax < bx else "right") if ay == by else "slant")
        if len(ways) == 1 and "slant" not in ways:
            return ways.pop()
        if self.graphics:
            g = self.graphics
            edges = [way for way, on in (("up", p.y <= g[1]), ("down", p.y >= g[3]),
                                         ("left", p.x <= g[0]), ("right", p.x >= g[2])) if on]
            if len(edges) == 1:
                return edges[0]
        if abs(p.x) == abs(p.y):
            return None
        if abs(p.y) > abs(p.x):
            return "up" if p.y < 0 else "down"
        return "left" if p.x < 0 else "right"


def load_symbol(path: str) -> Symbol:
    recs = schfile.load(path)
    sym = Symbol(path)
    pts: list[tuple[float, float]] = []
    for r in recs:
        if r.kind == "K":
            # a backslash in a brace block escapes the next character; undo that level first, or a
            # template with a quoted default (written \\\\" in the file) ends at that default
            sym.attrs = schfile.parse_attrs(re.sub(r"\\(.)", r"\1", r.fields[-1], flags=re.S))
        elif r.kind == "B" and r.layer == 5:
            x1, y1, x2, y2 = r.coords
            a = r.attrs
            sym.pins.append(Pin(a.get("name", ""), a.get("dir", ""), (x1 + x2) / 2, (y1 + y2) / 2))
        elif r.kind in ("L", "B"):
            x1, y1, x2, y2 = r.coords
            pts += [(x1, y1), (x2, y2)]
            if r.kind == "L":
                sym.segments.append((x1, y1, x2, y2))
        elif r.kind == "P":
            n = int(r.fields[1])
            cs = [float(v) for v in r.fields[2:2 + 2 * n]]
            poly = list(zip(cs[0::2], cs[1::2]))
            pts += poly
            sym.segments += [(*a, *b) for a, b in zip(poly, poly[1:])]
        elif r.kind == "A":
            x, y, rad = (float(v) for v in r.fields[1:4])
            pts += [(x - rad, y - rad), (x + rad, y + rad)]
        elif r.kind == "T":
            sym.texts.append((r.text, r.xy[0], r.xy[1], r.rot, r.flip, r.size, r.attrs))
    if pts:
        sym.graphics = bbox_of(pts)
    return sym


# ------------------------------------------------------------------------------ resolution
def resolve_symbol(symref: str, lib_paths: list[str], lib_map: dict[str, str] | None = None) -> str | None:
    """Find the .sym file of a library-qualified reference such as sky130_fd_pr/nfet3_g5v0d10v5.

    lib_map is the library registry ({name: directory}, config.read_defs): a library it names is
    looked up there first, in either layout. Then, under each entry of lib_paths, in order:
      <root>/<lib>/<cell>.sym                      flat layout
      <root>/<lib>/<cell>/symbol/<cell>.sym        nested layout (xschem-claude registry)
      <root>/<cell>.sym, <root>/<cell>/symbol/<cell>.sym   when root is the library itself
    An absolute or already-suffixed reference is tried as given first.
    """
    ref = symref[:-4] if symref.endswith(".sym") else symref
    if os.path.isabs(symref) and os.path.isfile(symref):
        return symref
    lib, _, cell = ref.rpartition("/")
    cands = []
    if lib_map and lib in lib_map:
        cands += [os.path.join(lib_map[lib], cell + ".sym"), os.path.join(lib_map[lib], cell, "symbol", cell + ".sym")]
    for root in lib_paths:
        cands += [os.path.join(root, ref + ".sym")]
        if lib:
            cands += [os.path.join(root, lib, cell, "symbol", cell + ".sym")]
            if os.path.basename(root.rstrip("/")) == lib:
                cands += [os.path.join(root, cell + ".sym"), os.path.join(root, cell, "symbol", cell + ".sym")]
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


class SymbolCache:
    def __init__(self, lib_paths: list[str], lib_map: dict[str, str] | None = None):
        self.lib_paths = lib_paths
        self.lib_map = lib_map or {}
        self._cache: dict[str, Symbol | None] = {}
        self.missing: set[str] = set()

    def get(self, symref: str) -> Symbol | None:
        if symref not in self._cache:
            p = resolve_symbol(symref, self.lib_paths, self.lib_map)
            if p is None:
                self.missing.add(symref)
                self._cache[symref] = None
            else:
                self._cache[symref] = load_symbol(p)
        return self._cache[symref]


# ------------------------------------------------------------------------------ instances
@dataclass
class Placed:
    rec: schfile.Rec
    symbol: Symbol | None

    @property
    def name(self) -> str:
        return self.rec.name

    def pins(self) -> dict[str, tuple[float, float]]:
        if self.symbol is None:
            return {}
        x, y = self.rec.xy
        return {p.name: place(p.x, p.y, x, y, self.rec.rot, self.rec.flip) for p in self.symbol.pins}

    def lead(self, pin: str) -> str | None:
        """Which way the pin's lead points as the instance is turned and flipped: "up", "down",
        "left", "right" or None."""
        return turned(self.symbol.lead(pin) if self.symbol else None, self.rec.rot, self.rec.flip)

    def bbox(self) -> BBox | None:
        """Graphics box of the instance (symbol lines/boxes, pins; no texts)."""
        if self.symbol is None or self.symbol.graphics is None:
            return None
        x, y = self.rec.xy
        g = self.symbol.graphics
        pts = [place(cx, cy, x, y, self.rec.rot, self.rec.flip) for cx, cy in
               ((g[0], g[1]), (g[2], g[1]), (g[0], g[3]), (g[2], g[3]))]
        return bbox_of(pts)

    def text_boxes(self) -> list[tuple[str, BBox]]:
        """Estimated boxes of the symbol's texts as this instance prints them (@attr substituted)."""
        if self.symbol is None:
            return []
        attrs = dict(self.symbol.template)
        attrs.update(self.rec.attrs)
        # attribute values are read as the file has them; the sheet prints {vos}, not \{vos\}
        attrs = {k: schfile.unescape(v) for k, v in attrs.items()}
        x0, y0 = self.rec.xy
        out = []
        for text, tx, ty, trot, tflip, size, tattrs in self.symbol.texts:
            if is_annotation(text, tattrs):
                continue
            shown = substitute(text, attrs)
            if not shown.strip():
                continue
            # the text's own rot/flip compose with the instance's
            ax, ay = place(tx, ty, x0, y0, self.rec.rot, self.rec.flip)
            rot = (trot + self.rec.rot) % 4
            flip = tflip ^ self.rec.flip
            out.append((shown, text_bbox(shown, ax, ay, rot, flip, size, *centred(tattrs))))
        return out


_AT = re.compile(r"@(\w+)")
_ANNOT = re.compile(r"spice_get_|tcleval\(|@#|net_name")


def is_annotation(text: str, attrs: dict[str, str]) -> bool:
    """Texts that show only with simulation annotation (node voltages, currents, tcleval
    expressions) or are hidden; they do not take space on a plain drawing."""
    if "hide" in attrs or attrs.get("floater") in ("true", "1"):
        return True
    return bool(_ANNOT.search(text))


def substitute(text: str, attrs: dict[str, str]) -> str:
    """Replace @key by the instance attribute; @symname/@pinlist and unknown keys print as the key name
    (a rough stand-in; tcleval(...) texts are left as written)."""
    def rep(m):
        k = m.group(1)
        if k == "symname":
            return "symname"
        return attrs.get(k, k)
    return _AT.sub(rep, text)


def placed_instances(recs: list[schfile.Rec], cache: SymbolCache) -> list[Placed]:
    return [Placed(r, cache.get(r.symref)) for r in recs if r.kind == "C"]
