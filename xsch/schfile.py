"""Read and write xschem .sch and .sym text.

Grammar (xschem file_version 1.2 / 1.3). One record per line, except that a brace block {...}
may span lines. A brace inside a block is written \\{ or \\}.

  v {xschem version=... file_version=...}      header
  G {} K {} V {} S {} F {} E {}                 global blocks (K carries a symbol's type/format/template)
  L layer x1 y1 x2 y2 {attrs}                   line
  B layer x1 y1 x2 y2 {attrs}                   rectangle; layer 5 in a symbol = a pin box
  P layer n x1 y1 ... xn yn {attrs}             polygon
  A layer x y r a b {attrs}                     arc
  T {text} x y rot flip hsize vsize {attrs}     text; flip 1 anchors the text at its right end
  N x1 y1 x2 y2 {attrs}                         wire
  C {symref} x y rot flip {attrs}               instance

Instance attributes are key=value pairs separated by whitespace or newlines; a value with
spaces is double-quoted. Records are kept in file order: the SPICE netlister walks the C
records in that order, and ngspice's results depend on it at the 1e-4 level, so a tool that
rewrites a sheet must keep instance order.
"""
from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass, field
from typing import Iterator

HEADER = "v {xschem version=3.4.8RC file_version=1.3}\nG {}\nK {}\nV {}\nS {}\nF {}\nE {}\n"

# fields per record type: a field is a {brace block} or a whitespace-delimited token
_NFIELDS = {"v": 1, "G": 1, "K": 1, "V": 1, "S": 1, "F": 1, "E": 1,
            "L": 6, "B": 6, "A": 7, "T": 8, "N": 5, "C": 6}


@dataclass
class Rec:
    kind: str
    fields: list[str]
    line: int = 0  # 1-based line of the record in the file
    braced: list[bool] = field(default_factory=list)  # which fields were {brace blocks}

    # --- accessors (valid for the matching kind) -------------------------------------------
    @property
    def attrs(self) -> dict[str, str]:
        return parse_attrs(self.fields[-1]) if self.fields else {}

    @property
    def symref(self) -> str:          # C
        return self.fields[0]

    @property
    def xy(self) -> tuple[float, float]:   # C, T
        return float(self.fields[1]), float(self.fields[2])

    @property
    def rot(self) -> int:             # C, T
        return int(self.fields[3])

    @property
    def flip(self) -> int:            # C, T
        return int(self.fields[4])

    @property
    def text(self) -> str:            # T
        return unescape(self.fields[0])

    @property
    def size(self) -> float:          # T (hsize)
        return float(self.fields[5])

    @property
    def coords(self) -> tuple[float, float, float, float]:   # N; L/B after the layer
        f = self.fields[1:5] if self.kind in ("L", "B") else self.fields[0:4]
        return tuple(float(v) for v in f)  # type: ignore[return-value]

    @property
    def layer(self) -> int:           # L, B, P, A
        return int(self.fields[0])

    @property
    def name(self) -> str:
        return self.attrs.get("name", "")

    def dumps(self) -> str:
        br = self.braced or [False] * len(self.fields)
        parts = [("{" + f + "}") if b else f for f, b in zip(self.fields, br)]
        return self.kind + " " + " ".join(parts) + "\n"


def escape(s: str) -> str:
    """Escape braces for a brace block (leaves already escaped ones alone)."""
    return re.sub(r"(?<!\\)([{}])", r"\\\1", s)


def unescape(s: str) -> str:
    return s.replace("\\{", "{").replace("\\}", "}")


def _read_fields(text: str, i: int, n: int) -> tuple[list[str], list[bool], int]:
    """Read n fields from text starting at i; returns (fields, braced flags, index after the last field)."""
    out: list[str] = []
    braced: list[bool] = []
    L = len(text)
    while len(out) < n:
        while i < L and text[i] in " \t\r\n":
            i += 1
        if i >= L:
            break
        if text[i] == "{":
            j = i + 1
            while j < L:
                if text[j] == "\\" and j + 1 < L:
                    j += 2
                    continue
                if text[j] == "}":
                    break
                j += 1
            out.append(text[i + 1:j])
            braced.append(True)
            i = j + 1
        else:
            j = i
            while j < L and text[j] not in " \t\r\n":
                j += 1
            out.append(text[i:j])
            braced.append(False)
            i = j
    return out, braced, i


def parse(text: str) -> list[Rec]:
    """Parse the text of a .sch or .sym file into records, in file order."""
    recs: list[Rec] = []
    i, L = 0, len(text)
    while i < L:
        while i < L and text[i] in " \t\r\n":
            i += 1
        if i >= L:
            break
        line = text.count("\n", 0, i) + 1
        k = text[i]
        if k == "P":                      # polygon: layer, npoints, 2*npoints coords, attrs
            head, hb, j = _read_fields(text, i + 1, 2)
            npts = int(head[1])
            rest, rb, j = _read_fields(text, j, 2 * npts + 1)
            recs.append(Rec("P", head + rest, line, hb + rb))
            i = j
            continue
        if k not in _NFIELDS:
            # unknown record: skip to end of line
            j = text.find("\n", i)
            i = L if j < 0 else j + 1
            continue
        fields, braced, j = _read_fields(text, i + 1, _NFIELDS[k])
        recs.append(Rec(k, fields, line, braced))
        i = j
    return recs


def load(path: str) -> list[Rec]:
    with open(path, encoding="utf-8", errors="replace") as f:
        return parse(f.read())


def dumps(recs: list[Rec]) -> str:
    return "".join(r.dumps() for r in recs)


def instances(recs: list[Rec]) -> Iterator[Rec]:
    return (r for r in recs if r.kind == "C")


def wires(recs: list[Rec]) -> Iterator[Rec]:
    return (r for r in recs if r.kind == "N")


def texts(recs: list[Rec]) -> Iterator[Rec]:
    return (r for r in recs if r.kind == "T")


_ATTR = re.compile(r'([^\s=]+)=("(?:[^"\\]|\\.)*"|\S*)')


def parse_attrs(s: str) -> dict[str, str]:
    """key=value pairs; a double-quoted value keeps its spaces (quotes removed)."""
    out: dict[str, str] = {}
    for m in _ATTR.finditer(s):
        v = m.group(2)
        if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
            v = v[1:-1]
        out[m.group(1)] = v
    return out


def format_attrs(attrs: dict[str, str], sep: str = "\n") -> str:
    parts = []
    for k, v in attrs.items():
        v = str(v)
        if any(c in v for c in " \t\n") and not (v.startswith('"') and v.endswith('"')):
            v = '"' + v + '"'
        parts.append(f"{k}={v}")
    return sep.join(parts)


# ------------------------------------------------------------------------------ instance groups
# A group is stored on its members: xgroups=<group>:<prop>,<prop> on every member, the entries of
# several groups separated by a space. The premium build of xschem keeps the named properties
# identical across the members; xschem-claude keeps the attribute and netlists as if it were not
# there. Sheet.group writes it; xsch.groups reads and checks it.
GROUP_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\Z")
# xschem's own instance attributes, which a group can never force (the premium build's
# `xschem groups excluded` is the authority)
GROUP_OWN_KEYS = frozenset(
    "name xgroups spice_ignore spectre_ignore verilog_ignore vhdl_ignore tedax_ignore lvs_ignore "
    "highlight lock hide hide_texts embed attach voltage current spice_data annot_dx annot_dy".split())


def parse_xgroups(value: str) -> list[tuple[str, list[str]]]:
    """[(group, [properties])] of an xgroups value, in the order written."""
    out = []
    for entry in value.split():
        name, _, props = entry.partition(":")
        out.append((name, [q for q in props.split(",") if q]))
    return out


def format_xgroups(entries: list[tuple[str, list[str]]]) -> str:
    return " ".join(f"{name}:{','.join(props)}" for name, props in entries)


# ------------------------------------------------------------------------------ writers
def cell_paths(lib_dir: str, cell: str, layout: str = "flat") -> tuple[str, str]:
    """(schematic path, symbol path) of a cell in a library directory.

    flat:   <lib>/<cell>.sch and <lib>/<cell>.sym
    nested: <lib>/<cell>/schematic/<cell>.sch and <lib>/<cell>/symbol/<cell>.sym
            (the layout of xschem-claude's library registry)
    """
    if layout == "nested":
        return (os.path.join(lib_dir, cell, "schematic", cell + ".sch"),
                os.path.join(lib_dir, cell, "symbol", cell + ".sym"))
    if layout != "flat":
        raise ValueError(f"layout must be flat or nested, not {layout!r}")
    return os.path.join(lib_dir, cell + ".sch"), os.path.join(lib_dir, cell + ".sym")


class Sheet:
    """A schematic under construction: each call appends one record.

    Coordinates are xschem units (the default grid is 20, pins sit on it; 10 is fine for
    text). Instances are written in call order, which is the netlist order. group() is the one
    call that touches earlier records: it adds an attribute to its members, in place.

    inst() and tap() return where the placed pins landed, read from the symbol file with the
    rotation and flip applied. The symbols are found through `cache` (a geom.SymbolCache), or
    without one through the project's xsch.ini.
    """

    def __init__(self, header: str = HEADER, cache=None):
        self.lines: list[str] = [header]
        self.cache = cache
        self.n = 0  # counter for auto-named pins and labels
        self._inst: dict[str, tuple[int, str, str, dict[str, str]]] = {}  # name -> line index, symref, record head, attrs
        self._twice: set[str] = set()  # instance names used more than once

    # text and wires -----------------------------------------------------------------------
    def text(self, s: str, x: float, y: float, size: float = 0.25, rot: int = 0, flip: int = 0,
             layer: int | None = None) -> None:
        attrs = f"layer={layer}" if layer is not None else ""
        self.lines.append(f"T {{{escape(s)}}} {_n(x)} {_n(y)} {rot} {flip} {size} {size} {{{attrs}}}\n")

    def wire(self, x1: float, y1: float, x2: float, y2: float, lab: str | None = None) -> None:
        if (x1, y1) == (x2, y2):
            return
        attrs = f"lab={lab}" if lab else ""
        self.lines.append(f"N {_n(x1)} {_n(y1)} {_n(x2)} {_n(y2)} {{{attrs}}}\n")

    def path(self, *pts: tuple[float, float]) -> None:
        """Wires through consecutive points (orthogonal legs are the drawing rule)."""
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            self.wire(x1, y1, x2, y2)

    def vh(self, x1: float, y1: float, x2: float, y2: float) -> None:
        """A wire from (x1, y1) to (x2, y2) that leaves vertically and arrives horizontally. It is
        the way out of a pin on the top or bottom of a device: the wire continues the pin's lead
        and turns at y2, the height at which it joins its trunk. Two branches onto one trunk get
        different heights, so that no four wires meet in one point."""
        self.path((x1, y1), (x1, y2), (x2, y2))

    def hv(self, x1: float, y1: float, x2: float, y2: float) -> None:
        """A wire from (x1, y1) to (x2, y2) that leaves horizontally and arrives vertically: the
        way out of a pin on the left or right of a device (a gate), and into a pin on the top or
        bottom of one."""
        self.path((x1, y1), (x2, y1), (x2, y2))

    def notes(self, notes: list[str], box: tuple[float, float, float, float], title: str | None = None,
              size: float = 0.25, lift: float = 100, where: str | None = None) -> str:
        """The title and the notes of the sheet, put where the drawing stays largest on the
        reader's screen. `box` is the drawing: x1, y1, x2, y2 of its pins and wires.

        above   over the drawing, from its left edge: the last line `lift` units above the
                drawing's top, no line passing its rightmost pin (a longer note is wrapped there,
                one text of several lines), the block growing upwards.
        beside  to the right of the drawing, its top at the drawing's top, wrapped to a column.
                This is for a narrow sheet, whose notes above it would make a tall page with the
                drawing small in it.
        The choice is computed for a 16:9 screen: above, unless beside shows the drawing at least
        a quarter larger; `where` forces one. A note that holds line breaks keeps them. Returns
        "above" or "beside". Text widths are estimates (geom): look at the render."""
        from . import geom
        x1, y1, x2, y2 = box
        lh = geom.LINE_PITCH * size

        def block(width: float):
            """(offset from the block's top, text, size) of each text, and the block's height."""
            out, y, h = [], 0.0, 0.0
            if title:
                lines = geom.wrap(title, width, TITLE_SIZE)
                out.append((0.0, "\n".join(lines), TITLE_SIZE))
                h = len(lines) * geom.LINE_PITCH * TITLE_SIZE
                y = 65 + (len(lines) - 1) * geom.LINE_PITCH * TITLE_SIZE
            for note in notes:
                lines = geom.wrap(note, width, size)
                out.append((y, "\n".join(lines), size))
                h = y + len(lines) * lh
                y = h + 100 * size - lh               # one-line notes stand 25 apart
            return out, h

        def shown(width: float, height: float) -> float:
            return min(16 / max(width, 1), 9 / max(height, 1))      # the scale at which a 16:9 screen shows the page

        texts, h = block(x2 - x1)
        top = y1 - lift - (h - lh if notes else 40)
        best = ("above", x1, top, texts, shown(x2 - x1, y2 - top))
        if where != "above" and (title or notes):
            widest = max(geom.text_width(t, TITLE_SIZE if i == 0 and title else size)
                         for i, t in enumerate(([title] if title else []) + list(notes)))
            for col in range(NOTE_COLUMN, max(NOTE_COLUMN, int(widest) + 20) + 1, 20):
                texts, h = block(col)
                scale = shown(x2 - x1 + NOTES_BESIDE + col, max(y2 - y1, h))
                if best[0] == "above" and (where == "beside" or scale >= 1.25 * best[4]) or best[0] == "beside" and scale > best[4]:
                    best = ("beside", x2 + NOTES_BESIDE, y1, texts, scale)
        place, x, top, texts, _ = best
        for dy, text, sz in texts:
            self.text(text, x, math.floor(top + dy), sz)
        return place

    # buses --------------------------------------------------------------------------------
    def bus(self, *pts: tuple[float, float], lab: str | None = None) -> None:
        """Bus wires (drawn thick) through consecutive points. A wire is a bus because of the
        name on it, so `lab` (T[7:0], 5*VSS) puts a wire label at the middle of the first leg;
        without it the bus takes its name from a label or a bus pin elsewhere on it."""
        legs = [(a, b) for a, b in zip(pts, pts[1:]) if a != b]
        for (x1, y1), (x2, y2) in legs:
            self.lines.append(f"N {_n(x1)} {_n(y1)} {_n(x2)} {_n(y2)} {{bus=true}}\n")
        if lab and legs:
            (x1, y1), (x2, y2) = legs[0]
            self.lab(round((x1 + x2) / 20) * 10, round((y1 + y2) / 20) * 10, lab, rot=0 if y1 == y2 else 1, wire=True)

    def tap(self, x: float, y: float, lab: str, rot: int = 0, flip: int = 0) -> "Pins":
        """A bus tap with its bus end at the point: the tapped end carries the bus's name with
        `lab` appended ("[4:0]", "[3]") and is where the slice is wired on. Returns both ends,
        {"bus": (x, y), "tap": (x, y)}. A tap is a connector: neither end counts as a connection."""
        self.n += 1
        ends = self._pins("devices/bus_tap", x, y, rot, flip)
        if not ends:
            raise FileNotFoundError("devices/bus_tap was not found, so the tapped end is unknown: run in a project "
                                    "with an xsch.ini, or give the Sheet a cache")
        self.lines.append(f"C {{devices/bus_tap}} {_n(x)} {_n(y)} {rot} {flip} {{name=l{self.n}\nlab={lab}}}\n")
        return ends

    def noconn(self, x: float, y: float, width: int = 1, rot: int = 0) -> None:
        """A no-connect on a pin or a wire end that is open on purpose, as wide as the net it
        sits on: one bussed no-connect covers a bus (the instance is named l<n>[width-1:0]).
        Its mark lies to the left of the point (rot 0), above it (1), to the right (2) or below
        (3): point it away from the wire."""
        self.n += 1
        name = f"l{self.n}" + (f"[{width - 1}:0]" if width > 1 else "")
        self.lines.append(f"C {{devices/noconn}} {_n(x)} {_n(y)} {rot} 0 {{name={name}}}\n")

    # pins and labels ----------------------------------------------------------------------
    def pin(self, kind: str, x: float, y: float, lab: str, flip: int = 0, rot: int = 0) -> None:
        """kind: ipin | opin | iopin (devices library)."""
        self.n += 1
        self.lines.append(f"C {{devices/{kind}}} {_n(x)} {_n(y)} {rot} {flip} {{name=p{self.n}\nlab={lab}}}\n")

    def lab(self, x: float, y: float, lab: str, flip: int = 0, rot: int = 0, wire: bool = False) -> None:
        """A net label. lab_pin at a wire end or pin; lab_wire on a wire run (wire=True).
        flip 1 puts the text to the right of the point, flip 0 to the left; rot 1 is vertical."""
        kind = "lab_wire" if wire else "lab_pin"
        self.n += 1
        self.lines.append(f"C {{devices/{kind}}} {_n(x)} {_n(y)} {rot} {flip} "
                          f"{{name=l{self.n}\nsig_type=std_logic\nlab={lab}}}\n")

    def gnd(self, x: float, y: float, lab: str = "0", rot: int = 0) -> None:
        """A ground symbol with its pin at the point. It carries lab= itself: xschem does not
        take the symbol's default, and a ground without it netlists as an auto-named net."""
        self.n += 1
        self.lines.append(f"C {{devices/gnd}} {_n(x)} {_n(y)} {rot} 0 {{name=l{self.n}\nlab={lab}}}\n")

    # instances ----------------------------------------------------------------------------
    def inst(self, symref: str, name: str, x: float, y: float, rot: int = 0, flip: int = 0,
             attrs: dict[str, str] | None = None, **kw: str) -> "Pins":
        """Place a symbol. symref is the library-qualified symbol name (e.g. sky130_fd_pr/nfet3_g5v0d10v5);
        attributes come from attrs and/or keyword arguments, name first. A name such as R[3:0]
        places a bussed instance: four elements, each pin four times as wide.

        Returns where the pins landed, {pin: (x, y)}, rotation and flip applied, so a wire starts
        at `p["D"]` and not at a coordinate worked out by hand. It is empty when the symbol file
        was not found."""
        a = {"name": name}
        a.update(attrs or {})
        a.update(kw)
        head = f"C {{{symref}}} {_n(x)} {_n(y)} {rot} {flip} "
        if name in self._inst:
            self._twice.add(name)
        self._inst[name] = (len(self.lines), symref, head, a)
        self.lines.append(head + "{" + escape(format_attrs(a)) + "}\n")
        return self._pins(symref, x, y, rot, flip)

    def _pins(self, symref: str, x: float, y: float, rot: int, flip: int) -> "Pins":
        from . import config, geom      # geom reads symbols through this module
        if self.cache is None:
            st = config.load()
            self.cache = geom.SymbolCache(st.libs, config.read_defs(st.defs))
        sym = self.cache.get(symref)
        out = Pins(symref)
        if sym is not None:
            out.update({p.name: geom.place(p.x, p.y, x, y, rot, flip) for p in sym.pins})
        return out

    def group(self, name: str, members: list[str], forced: list[str] | str) -> None:
        """Make an instance group: `members` (names of two or more instances already placed, all
        of one symbol) keep the `forced` properties identical ("W L nf", or a list).

        Written on every member as xgroups=<name>:<prop>,<prop>. The premium build of xschem
        enforces the group; xschem-claude keeps the attribute and netlists as before. Raises
        ValueError for what this writer can tell is wrong: fewer than two members, two symbols,
        a bad or repeated name, a property that is xschem's own, or values that differ as text
        (1u and 1e-6 differ: a group is made of devices that already agree, never by changing
        one). A property that no member carries takes the symbol's default; that, and whether
        the symbol is a device at all, is checked by `xsch groups`.
        """
        props = forced.split() if isinstance(forced, str) else list(forced)
        if not GROUP_NAME.match(name) or "." in name:
            raise ValueError(f"group name {name!r}: letters, digits, _ and - only, not starting with -")
        taken = {g for _, _, _, a in self._inst.values() for g, _ in parse_xgroups(a.get("xgroups", ""))}
        if name in taken:
            raise ValueError(f"a group named {name} already exists on this sheet")
        if len(members) < 2 or len(set(members)) != len(members):
            raise ValueError(f"group {name}: needs two or more different instances, got {' '.join(members) or 'none'}")
        for m in members:
            if m not in self._inst:
                raise ValueError(f"group {name}: {m} is not an instance placed on this sheet (place it first)")
            if m in self._twice:
                raise ValueError(f"group {name}: the name {m} was given to more than one instance")
        first = members[0]
        for m in members[1:]:
            if self._inst[m][1] != self._inst[first][1]:
                raise ValueError(f"group {name}: {m} is {self._inst[m][1]}, {first} is {self._inst[first][1]}; "
                                 "a group has one symbol")
        if not props or len(set(props)) != len(props):
            raise ValueError(f"group {name}: name the properties to force, each once")
        for q in props:
            if q in GROUP_OWN_KEYS or not re.fullmatch(r"[^\s:,=]+", q):
                raise ValueError(f"group {name}: {q!r} cannot be forced (xschem's own attribute, or not a property name)")
            have = [m for m in members if q in self._inst[m][3]]
            if have and len(have) != len(members):
                lack = [m for m in members if m not in have]
                raise ValueError(f"group {name}: {q} is written on {' '.join(have)} but not on {' '.join(lack)}; "
                                 "write it on every member or on none")
            values = {str(self._inst[m][3][q]) for m in have}
            if len(values) > 1:
                shown = ", ".join(f"{m} {self._inst[m][3][q]}" for m in members)
                raise ValueError(f"group {name}: {q} differs as text ({shown}); the members must already agree")
        for m in members:
            i, _, head, a = self._inst[m]
            a["xgroups"] = format_xgroups(parse_xgroups(a.get("xgroups", "")) + [(name, props)])
            self.lines[i] = head + "{" + escape(format_attrs(a)) + "}\n"

    def raw(self, s: str) -> None:
        self.lines.append(s if s.endswith("\n") else s + "\n")

    # a leg that carries a static current shows it on its rail --------------------------------
    def leg(self, x: float, rail_y: float, txt: str, below: bool = False, size: float = 0.25) -> None:
        """The static current of a leg, centred on x: 40 units above a VDD rail, 15 below a VSS
        rail. A leg without static current gets no text; a zero is refused."""
        if is_zero(txt):
            raise ValueError(NO_ZERO.format(txt=txt))
        y = rail_y + 15 if below else rail_y - 40
        self.lines.append(f"T {{{escape(txt)}}} {_n(x)} {_n(y)} 0 0 {size} {size} {{hcenter=true}}\n")

    # output -------------------------------------------------------------------------------
    def dumps(self) -> str:
        return "".join(self.lines)

    def write(self, path: str) -> str:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.dumps())
        return path


class Pins(dict):
    """{pin: (x, y)} of a placed instance. Asking for a pin it does not hold says why."""

    def __init__(self, symref: str):
        super().__init__()
        self.symref = symref

    def __missing__(self, pin):
        if not self:
            raise KeyError(f"the symbol {self.symref} was not found, so its pins are unknown (no xsch.ini here? "
                           "give the Sheet a cache)")
        raise KeyError(f"{self.symref} has no pin {pin!r}; pins: {' '.join(self)}")


TITLE_SIZE = 0.4
NOTES_BESIDE = 160    # from the drawing's rightmost pin to a note block beside it: room for the port names there
NOTE_COLUMN = 300     # the narrowest column a note block beside the drawing is wrapped to
_ZERO = re.compile(r"[+-]?(0+\.?0*|\.0+)\s*[a-zA-Z\u00b5]*\s*(\(.*\))?")
NO_ZERO = ("leg current {txt!r}: a leg shows a current only when it carries a static one; a leg that carries "
           "none (logic, a switch, a level shifter, a start-up leg) gets no text, not a zero")


def is_zero(txt: str) -> bool:
    """A leg current that says zero: 0, 0 uA, 0.0 A, 0 (start-up)."""
    return bool(_ZERO.fullmatch(txt.strip()))


def _n(v: float) -> str:
    """Coordinates: integers print without a decimal point (xschem writes 100, not 100.0)."""
    return str(int(v)) if float(v).is_integer() else repr(float(v))


def write_sym(path: str, cell: str, body: list[str], pins: list[tuple], hw: float, hh: float = 100,
              template: str = "name=x1", fmt: str = "@name @pinlist @symname",
              sym_type: str = "subcircuit", title: bool = True) -> str:
    """Write a box symbol.

    body: extra records (strings ending in newline) drawn inside the box, e.g. a triangle.
    pins: (name, dir, x, y, side) with dir in/out/inout and side l/r/t/b; the pin box sits at
          (x, y) on the box edge, a 20-unit lead points inward, the name is printed beside it.
    hw, hh: half width and half height of the box.
    """
    out = ["v {xschem version=3.4.8RC file_version=1.3}\nG {}\n",
           f'K {{type={sym_type}\nformat="{fmt}"\ntemplate="{template}"\n}}\n',
           "V {}\nS {}\nF {}\nE {}\n",
           f"L 4 -{hw} -{hh} {hw} -{hh} {{}}\nL 4 -{hw} {hh} {hw} {hh} {{}}\n"
           f"L 4 -{hw} -{hh} -{hw} {hh} {{}}\nL 4 {hw} -{hh} {hw} {hh} {{}}\n"]
    out += body
    for name, d, x, y, side in pins:
        if side == "l":
            out.append(f"L 4 {x} {y} {x+20} {y} {{}}\nT {{{name}}} {x+24} {y-6} 0 0 0.15 0.15 {{}}\n")
        elif side == "r":
            out.append(f"L 4 {x-20} {y} {x} {y} {{}}\nT {{{name}}} {x-24} {y-6} 0 1 0.15 0.15 {{}}\n")
        elif side == "t":
            out.append(f"L 4 {x} {y} {x} {y+20} {{}}\nT {{{name}}} {x+4} {y+22} 0 0 0.15 0.15 {{}}\n")
        else:
            out.append(f"L 4 {x} {y-20} {x} {y} {{}}\nT {{{name}}} {x+4} {y-34} 0 0 0.15 0.15 {{}}\n")
        out.append(f"B 5 {x-2.5} {y-2.5} {x+2.5} {y+2.5} {{name={name} dir={d}}}\n")
    if title:
        out.append(f"T {{{cell}}} {-hw+5} {-hh+2} 0 0 0.2 0.2 {{}}\nT {{@name}} {hw-5} {-hh+2} 0 1 0.2 0.2 {{}}\n")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("".join(out))
    return path


TRIANGLE = ["L 4 -80 -70 -80 70 {}\nL 4 -80 -70 60 0 {}\nL 4 -80 70 60 0 {}\n",
            "T {+} -72 -46 0 0 0.3 0.3 {}\nT {-} -72 34 0 0 0.3 0.3 {}\n"]
