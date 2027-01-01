"""Template placer: describe a cell as devices with their nets and a floorplan of columns; the
placer finds the rows, turns the devices, draws the wires to CONVENTIONS.md and checks that
the drawing is the circuit described.

    c = Cell("ota5", sky130)
    c.ports(inp="INP INN IB", out="OUT")
    c.devices('''
        MP1 p d1  d1  VDD  W=2 L=1
        MP2 p OUT d1  VDD  W=2 L=1
        M1  n d1  INP tail W=4 L=1 mult=2
        M2  n OUT INN tail W=4 L=1 mult=2
        MN1 n tail IB VSS  W=2 L=2 mult=2
        MN0 n IB  IB  VSS  W=2 L=2
    ''')
    c.columns("MN0 | MP1 M1 | MN1 | MP2 M2")      # left to right; ~ in front mirrors a column
    c.currents(MP1="5 uA", MP2="5 uA", MN1="10 uA (tail)", MN0="5 uA")
    print(c.write("lib/mylib"))

A leg shows a current only when it carries a static one: currents(MPX=None) says that a leg
carries none, and Cell(..., static=False) that the whole cell does (logic, a switch, a level
shifter); a zero is refused. title() and note() go over the drawing, wrapped at its rightmost
pin, or beside a narrow drawing (Sheet.notes decides which shows the drawing larger).

What is decided for you:
  rows     p-type devices hang from the upper rail, the others stand on the lower one; a device
           sits one row further from its rail than the device its lead lands on.
  turning  a pair (two devices of a row that share a lead net) has its gates outward; a mirror
           of two with its diode has them facing, on one straight gate bus; else the gate is
           on the left, or on the right in a column marked ~.
  wires    a rail net is a wire along the sheet; any other net is one horizontal trunk in the
           channel between two rows, with a straight drop from every lead and a short jog from
           every gate. A diode's gate-drain short is that trunk, drawn as the L it is.
  labels   a net named in bias() goes on 40-unit stubs; so does a terminal no trunk can reach.
           Both are said in the report, because every label needs its reason.
  check    the drawing's own connectivity (xsch.connect) must equal the description; a net whose
           wires fail the check is redrawn with labels, which cannot be wrong.
Instances are written in the order described, which is the netlist order.
"""
from __future__ import annotations

import os
import shlex
from dataclasses import dataclass, field
from itertools import combinations

from . import config, connect, geom, schfile
from .schfile import Sheet

RAIL_GAP = 30    # a rail to the device lead
EDGE = 30        # a row's pins to the first track of the channel beside it
TRACK = 40       # between parallel wires
STUB = 40        # a gate's label stub
LANE = 20        # a gate pin to the vertical wire that leaves it
COL_GAP = 40     # between one column's texts and the next column's
PORT_EXT = 60    # a trunk's end to its port pin
LINK_GAP = 40    # between two devices of a chain, and from a chain to the wire it lands on

GENERIC = {      # kinds every PDK has: the devices library's ideal elements
    "V": ("devices/vsource", ("p", "m")), "I": ("devices/isource", ("p", "m")),
    "R": ("devices/res", ("P", "M")), "C": ("devices/capa", ("p", "m")), "L": ("devices/ind", ("p", "m")),
}


class PlaceError(ValueError):
    pass


@dataclass
class Dev:
    name: str
    symref: str
    nets: dict[str, str]
    attrs: dict[str, str]
    leads: tuple[str, str] | None = None
    ctl: str | None = None
    hang: bool | None = None
    upside: bool = False
    gate: str | None = None          # 'l' or 'r' to force the gate's side
    block: bool = False
    sym: geom.Symbol | None = None
    col: int = -1
    row: int = -1
    rot: int = 0
    flip: int = 0
    x: float = 0.0                   # origin
    y: float = 0.0
    top: str = ""
    bot: str = ""
    host: "Dev | None" = None        # the device whose gate this one is in series with
    near: str = ""                   # its pin on the gate's side
    dx: float = 0.0                  # origin, from the column's axis
    link: "Link | None" = None       # the chain between two nets this device lies in

    def off(self, pin: str) -> tuple[float, float]:
        p = self.sym.pin(pin)
        return geom.rotate(p.x, p.y, self.rot, self.flip)

    def at(self, pin: str) -> tuple[float, float]:
        dx, dy = self.off(pin)
        return self.x + dx, self.y + dy


@dataclass
class Term:
    dev: Dev
    pin: str
    kind: str                        # top | bot | ctl | other | link (the end of a chain)
    acol: int = -1                   # link: the column whose axis the chain's end lands on


@dataclass
class Link:
    """Two-lead devices in series between two nets, lying on a track of their own: the
    compensation network between a first-stage output and the output node."""
    devs: list[Dev]
    pins: list[tuple[str, str]]      # per device: the pin toward the first net, toward the second
    chan: int = 0
    cols: tuple[int, int] = (0, 0)   # where the two ends land
    y: float = 0.0

    def length(self) -> float:
        return sum(abs(d.sym.pin(a).y - d.sym.pin(b).y) for d, (a, b) in zip(self.devs, self.pins)) \
            + LINK_GAP * (len(self.devs) - 1)


@dataclass
class Route:
    net: str
    chan: int
    terms: list[Term]
    port: str | None = None          # the port pin's kind, when the pin sits on this trunk
    tap: bool = False                # one device's own short (a diode) on a net that goes by label
    link: Link | None = None         # not a net: the track a chain lies on
    bus: tuple[Dev, Dev] | None = None
    x1: float = 0.0
    x2: float = 0.0
    pin_x: float | None = None
    pin_flip: int = 0
    group: int = 1                   # 0 from the row above only, 2 from the row below only, 1 both
    track: int = 0
    y: float = 0.0


class Canvas:
    """The wires and pin points drawn so far, each with its net: what a new wire may not touch."""

    def __init__(self):
        self.wires: list[tuple[str, connect.Seg]] = []
        self.points: dict[tuple[float, float], str] = {}
        self.boxes: list[geom.BBox] = []        # bodies no wire may pass through

    def fits(self, net: str, segs=(), pts=()) -> bool:
        for s in segs:
            if any(min(s[0], s[2]) < b[2] and max(s[0], s[2]) > b[0] and min(s[1], s[3]) < b[3]
                   and max(s[1], s[3]) > b[1] for b in self.boxes):
                return False                            # through a block
            if any(o != net and connect.wires_join(s, w) for o, w in self.wires):
                return False
            if any(o != net and connect.on_seg(px, py, s) for (px, py), o in self.points.items()):
                return False
        for px, py in pts:
            if self.points.get((px, py), net) != net or any(o != net and connect.on_seg(px, py, w)
                                                            for o, w in self.wires):
                return False
        return True

    def commit(self, net: str, segs=(), pts=()) -> None:
        self.wires.extend((net, s) for s in segs if s[:2] != s[2:])
        for p in pts:
            self.points[p] = net


def _tw(name: str) -> float:
    """Width a label's text takes (estimate, lab_pin size)."""
    return 14 * len(name) + 10


def _grid(v: float, up: bool = True, step: int = 20) -> float:
    q = v / step
    return step * (int(q) + (1 if up and q > int(q) else 0) - (1 if not up and q < int(q) else 0))


class Cell:
    def __init__(self, name: str, pdk=None, vdd: str = "VDD", vss: str = "VSS",
                 cache: geom.SymbolCache | None = None, static: bool = True):
        self.name, self.pdk, self.vdd, self.vss = name, pdk, vdd, vss
        self.cache = cache
        self.static = static                   # False: the cell draws no static current, so no leg shows one
        self.devs: dict[str, Dev] = {}
        self._cols: list[list[str]] = []
        self._mirror: list[bool] = []
        self._ports: dict[str, str] = {}
        self._bias: dict[str, str] = {}
        self._cur: dict[str, str] = {}
        self._title = ""
        self._notes: list[str] = []
        self._groups: list[tuple[str, list[str], str]] = []
        self.sheet: Sheet | None = None
        self.by_label: dict[str, str] = {}     # net -> why it is drawn with labels (after build)
        self.remarks: list[str] = []

    # ------------------------------------------------------------------ the description
    def dev(self, name: str, symref: str, nets: dict[str, str], attrs: dict[str, str] | None = None,
            leads: tuple[str, str] | None = None, ctl: str | None = None, hang: bool | None = None,
            upside: bool = False, gate: str | None = None) -> None:
        """One device: nets is {pin: net} for every pin of the symbol; leads are the two pins of
        its current path (found from the symbol when not given), ctl its gate or base; hang
        counts its row from the upper rail (p-type devices); upside draws it upside down."""
        if name in self.devs:
            raise PlaceError(f"{name} is described twice")
        self.devs[name] = Dev(name, symref, dict(nets), dict(attrs or {}), leads, ctl, hang, upside, gate)

    def block(self, name: str, symref: str, nets: dict[str, str], attrs: dict[str, str] | None = None) -> None:
        """A sub-cell or any symbol that is not a two-lead device: it takes a column of its own
        and every pin gets a label on a stub."""
        self.dev(name, symref, nets, attrs)
        self.devs[name].block = True

    def devices(self, text: str) -> None:
        """Lines `NAME KIND net ... key=value ...`, one device each, in netlist order. KIND is
        one of the PDK module's kinds (sky130: n p n18 p18 nvt npn res cap) or V I R C L from the
        devices library; the nets follow in the order the kind documents (FET: d g s [b]).
        gate=l or gate=r forces the gate's side, upside=1 draws a two-lead device upside down.
        A value with spaces is quoted: value="dc 1 ac 1"."""
        for ln in text.splitlines():
            try:
                tok = shlex.split(ln, comments=True)
            except ValueError as e:
                raise PlaceError(f"device line {ln.strip()!r}: {e}") from None
            if not tok:
                continue
            if len(tok) < 3:
                raise PlaceError(f"device line needs NAME KIND nets: {ln.strip()!r}")
            name, kind = tok[0], tok[1]
            nets = [t for t in tok[2:] if "=" not in t]
            par = dict(t.split("=", 1) for t in tok[2:] if "=" in t)
            place = {"gate": par.pop("gate", None), "upside": par.pop("upside", "0") not in ("0", "")}
            if kind in GENERIC:
                symref, pins = GENERIC[kind]
                if len(nets) != len(pins):
                    raise PlaceError(f"{name}: kind {kind} takes {len(pins)} nets, got {len(nets)}")
                self.dev(name, symref, dict(zip(pins, nets)), par, leads=pins, **place)
            elif self.pdk is not None and kind in getattr(self.pdk, "KINDS", ()):
                self.dev(name, **self.pdk.device(kind, nets, par, self.vdd, self.vss), **place)
            else:
                known = sorted(getattr(self.pdk, "KINDS", ())) + sorted(GENERIC)
                raise PlaceError(f"{name}: unknown kind {kind!r}; known: {' '.join(known)}")

    def ports(self, **kinds: str) -> None:
        """inp=, out=, inout= with net names; pins are written in the order given. The rails
        are inout ports without being named here."""
        sym = {"inp": "ipin", "out": "opin", "inout": "iopin"}
        for k, names in kinds.items():
            if k not in sym:
                raise PlaceError(f"ports(): {k}= is not one of inp, out, inout")
            for n in names.split():
                self._ports[n] = sym[k]

    def bias(self, nets: str, why: str = "bias") -> None:
        """Nets the reader need not follow (bias voltages, enables, trim bits): labels on
        40-unit stubs instead of wires. why is the reason the report gives for the labels."""
        for n in nets.split():
            self._bias[n] = why

    def columns(self, spec: str) -> None:
        """The floorplan: columns left to right separated by |, the devices of a column top to
        bottom. ~ in front of a column mirrors it (gates to the right). A two-lead device in
        series with one gate (an offset source) may be left out: it is drawn on the gate's line."""
        self._cols, self._mirror = [], []
        for part in spec.split("|"):
            names = part.split()
            self._mirror.append(bool(names) and names[0].startswith("~"))
            names = [n.lstrip("~") for n in names if n.lstrip("~")]
            if names:
                self._cols.append(names)
            else:
                self._mirror.pop()

    def currents(self, **by_device: str | None) -> None:
        """The static current of each leg that carries one, named by its device on the rail:
        MP1="2 uA". A leg that carries none is given as None and shows nothing; a zero is
        refused (CONVENTIONS.md: Leg currents on the sheet)."""
        for name, txt in by_device.items():
            if txt is not None and schfile.is_zero(txt):
                raise PlaceError(schfile.NO_ZERO.format(txt=txt) + f": currents({name}=None)")
        self._cur.update(by_device)

    def title(self, text: str) -> None:
        self._title = text

    def note(self, text: str) -> None:
        self._notes.append(text)

    def group(self, name: str, members: list[str] | str, forced: str) -> None:
        """An instance group (Sheet.group), made once the devices are placed."""
        self._groups.append((name, members.split() if isinstance(members, str) else list(members), forced))

    # ------------------------------------------------------------------ the result
    def xy(self, dev: str, pin: str) -> tuple[float, float]:
        """Where a pin landed (after build), for anything added to the sheet by hand."""
        return self.devs[dev].at(pin)

    def build(self) -> Sheet:
        self._prepare()
        forced: dict[str, str] = {}
        expected = {(d.name, p): n for d in self.devs.values() for p, n in d.nets.items()}
        for _ in range(len(expected) + 2):
            sheet = self._draw(forced)
            bad = connect.differences(connect.extract(schfile.parse(sheet.dumps()), self.cache), expected)
            if not bad:
                self.sheet = sheet
                return sheet
            new = {n: w for n, w in bad.items() if n not in forced}
            if not new:
                raise PlaceError("the drawing is not the circuit described, even with labels: "
                                 + "; ".join(f"{n} {w}" for n, w in sorted(bad.items())))
            forced.update({n: "its wires did not check (" + w + ")" for n, w in new.items()})
        raise PlaceError("no drawing passed the connectivity check")

    def write(self, lib_dir: str, layout: str = "flat", symbol: bool | None = None) -> str:
        """Build, write <lib>/<cell>.sch (and the .sym: None writes it only when there is none,
        so a redraw keeps the symbol its parents use) and return the short report."""
        sheet = self.sheet or self.build()
        sch, sym = schfile.cell_paths(os.path.abspath(lib_dir), self.name, layout)
        sheet.write(sch)
        lines = [f"wrote {os.path.relpath(sch)}"] + self.report()
        if symbol or (symbol is None and not os.path.exists(sym)):
            self._write_symbol(sym)
            lines.insert(1, f"wrote {os.path.relpath(sym)}")
        return "\n".join(lines)

    def report(self) -> list[str]:
        nets = {n for d in self.devs.values() for n in d.nets.values()}
        out = [f"placed {len(self.devs)} devices in {len(self._cols)} columns and {self.R} rows; {len(nets)} nets, "
               f"{len(nets) - len(self.by_label)} wired, {len(self.by_label)} by label; the drawing's connectivity "
               "is the description's"]
        if self.by_label:
            out.append("by label: " + "; ".join(f"{n} ({w})" for n, w in sorted(self.by_label.items())))
        return out + self.remarks

    # ------------------------------------------------------------------ preparation
    def _prepare(self) -> None:
        if self.cache is None:
            st = config.load()
            self.cache = geom.SymbolCache(st.libs, config.read_defs(st.defs))
        if not self._cols:
            raise PlaceError("no floorplan: call columns() with the devices of each column")
        placed = [n for col in self._cols for n in col]
        for n in placed:
            if n not in self.devs:
                raise PlaceError(f"columns(): {n} is not a device of this cell")
            if placed.count(n) > 1:
                raise PlaceError(f"columns(): {n} stands in more than one place")
        for d in self.devs.values():
            d.col, d.host = -1, None
        for i, col in enumerate(self._cols):
            for n in col:
                self.devs[n].col = i
        for d in self.devs.values():
            d.sym = self.cache.get(d.symref)
            if d.sym is None:
                raise PlaceError(f"{d.name}: symbol {d.symref} not found (xsch.ini names the library registry)")
            have = [p.name for p in d.sym.pins]
            for p in d.nets:
                if p not in have:
                    raise PlaceError(f"{d.name}: {d.symref} has no pin {p}; its pins are {' '.join(have)}")
            for p in have:
                if p not in d.nets:
                    raise PlaceError(f"{d.name}: no net given for pin {p} of {d.symref}")
            if d.block:
                continue
            if d.col >= 0 and len(self._cols[d.col]) > 1 and any(self.devs[n].block for n in self._cols[d.col]):
                raise PlaceError(f"{d.name} shares a column with a block; a block takes a column of its own")
            if d.leads is None:
                byx: dict[float, list[geom.Pin]] = {}
                for p in d.sym.pins:
                    byx.setdefault(p.x, []).append(p)
                line = max(byx.values(), key=len)
                if len(line) < 2:
                    raise PlaceError(f"{d.name}: {d.symref} has no two pins on one vertical line; describe it with block()")
                line.sort(key=lambda p: p.y)
                d.leads = (line[0].name, line[-1].name)
            a, b = (d.sym.pin(p) for p in d.leads)
            if a.x != b.x or a.y == b.y:
                raise PlaceError(f"{d.name}: the leads {d.leads[0]} and {d.leads[1]} of {d.symref} are not on one "
                                 "vertical line; describe it with block()")
            d.rot, d.flip = (2, 1) if d.upside else (0, 0)
            d.top, d.bot = sorted(d.leads, key=lambda p: d.off(p)[1])
            if d.hang is None:
                d.hang = d.ctl is None and d.nets[d.top] == self.vdd
        self._series()
        self._rows()

    def _series(self) -> None:
        """A two-lead device left out of the columns is drawn in series with a gate: lying on
        the gate's line, between the gate and whatever drives it (an offset or test source)."""
        users: dict[str, list[tuple[Dev, str]]] = {}
        for d in self.devs.values():
            for p, n in d.nets.items():
                users.setdefault(n, []).append((d, p))
        lost = []
        for d in self.devs.values():
            if d.col >= 0:
                continue
            for near in () if d.block or d.ctl else d.leads:
                n = d.nets[near]
                on = [(e, p) for e, p in users[n] if e is not d]
                if (len(on) == 1 and on[0][0].col >= 0 and on[0][1] == on[0][0].ctl
                        and n not in self._ports and n not in (self.vdd, self.vss)):
                    d.host, d.near = on[0][0], near
                    d.ctl = d.leads[1] if near == d.leads[0] else d.leads[0]
                    break
            if d.host is None:
                lost.append(d.name)
        # what is left: chains of two-lead devices between two nets (Rz and Cc), to lie on a track
        self._links: list[Link] = []
        free = {n: self.devs[n] for n in lost if not self.devs[n].block and not self.devs[n].ctl}

        def beyond(d: Dev, pin: str):
            on = [(e, q) for e, q in users[d.nets[pin]] if e is not d]
            ok = len(on) == 1 and on[0][0].name in free and d.nets[pin] not in self._ports
            return on[0] if ok else None

        while free:
            d = next(iter(free.values()))
            a, b = d.leads
            chain = [(d, a, b)]
            for grow_front in (True, False):
                while True:
                    e0, pa, pb = chain[0] if grow_front else chain[-1]
                    nxt = beyond(e0, pa if grow_front else pb)
                    if not nxt or any(nxt[0] is c[0] for c in chain):
                        break
                    e, q = nxt
                    other = e.leads[1] if q == e.leads[0] else e.leads[0]
                    chain.insert(0, (e, other, q)) if grow_front else chain.append((e, q, other))
            for c in chain:
                del free[c[0].name]
                lost.remove(c[0].name)
            link = Link([c[0] for c in chain], [(c[1], c[2]) for c in chain])
            for c in chain:
                c[0].link = link
            self._links.append(link)
        if lost:
            raise PlaceError("columns(): no column for " + " ".join(lost) + " (only two-lead devices may be left "
                             "out: one in series with a gate is drawn on the gate's line, a chain between two "
                             "nets on a line between them)")
        hosts = [d.host.name for d in self.devs.values() if d.host]
        twice = sorted({h for h in hosts if hosts.count(h) > 1})
        if twice:
            raise PlaceError("more than one device in series with the gate of " + " ".join(twice)
                             + ": give all but one a column")

    def _coldevs(self) -> list[Dev]:
        return [d for d in self.devs.values() if not d.block and d.host is None and d.link is None]

    def _rows(self) -> None:
        devs = self._coldevs()
        if not devs:
            raise PlaceError("nothing to place: the cell has no two-lead device")
        top = {d.name: d.nets[d.top] for d in devs}
        bot = {d.name: d.nets[d.bot] for d in devs}
        hang = {d.name: bool(d.hang) for d in devs}
        for _ in devs:      # a device hangs only if everything between it and the upper rail hangs
            for d in devs:
                if hang[d.name] and any(not hang[e.name] for e in devs if e is not d and bot[e.name] == top[d.name]
                                        and top[d.name] != self.vdd):
                    hang[d.name] = False

        # the order written in a column counts where the connections leave a choice: of two
        # devices that hang (or stand) in one column, the one named first is the upper one
        after_up, after_down = [], []
        for col in self._cols:
            for group, pairs in ((True, after_up), (False, after_down)):
                names = [n for n in col if n in hang and hang[n] == group]
                pairs += list(zip(names, names[1:])) if group else list(zip(names[1:], names))

        def chain(first: dict[str, str], nxt: dict[str, str], rail: str, group: bool,
                  after: list[tuple[str, str]]) -> dict[str, int]:
            lvl = {d.name: 0 for d in devs}
            for _ in range(len(devs) + 2):
                changed = False
                for d in devs:
                    if hang[d.name] != group or first[d.name] == rail:
                        continue
                    on = [lvl[e.name] for e in devs if e is not d and hang[e.name] == group and nxt[e.name] == first[d.name]]
                    on += [lvl[a] for a, b in after if b == d.name]
                    v = 1 + max(on) if on else 0
                    if v != lvl[d.name]:
                        lvl[d.name], changed = v, True
                if not changed:
                    for a, b in after:      # a device on its rail cannot move: the order must already hold
                        if lvl[b] <= lvl[a]:
                            upper, lower = (a, b) if group else (b, a)
                            raise PlaceError(f"{upper} is named above {lower} in its column, which contradicts the "
                                             "connections (name a column's devices top to bottom)")
                    return lvl
            raise PlaceError("rows cannot be found: the leads form a loop, or the order written in a column "
                             "contradicts the connections (name a column's devices top to bottom)")

        up, down = chain(top, bot, self.vdd, True, after_up), chain(bot, top, self.vss, False, after_down)
        self.nt = 1 + max((up[d.name] for d in devs if hang[d.name]), default=-1)
        self.nb = 1 + max((down[d.name] for d in devs if not hang[d.name]), default=-1)
        self.R = self.nt + self.nb
        self._cell: dict[tuple[int, int], Dev] = {}
        for d in devs:
            d.row = up[d.name] if hang[d.name] else self.nt + self.nb - 1 - down[d.name]
            other = self._cell.setdefault((d.col, d.row), d)
            if other is not d:
                raise PlaceError(f"{d.name} and {other.name} would stand in one place (column {d.col + 1}, row "
                                 f"{d.row + 1} from the top): give one of them another column")
        for d in self.devs.values():
            if d.block:
                for r in range(self.R):
                    self._cell[(d.col, r)] = d
        # each chain: a channel both of its end nets drop a lead into, in two different columns
        for k in self._links:
            ends = (k.devs[0].nets[k.pins[0][0]], k.devs[-1].nets[k.pins[-1][1]])
            reach = []
            for n in ends:
                r: dict[int, set[int]] = {}
                for d in devs:
                    for pin, kind in ((d.top, "top"), (d.bot, "bot")):
                        if d.nets[pin] == n:
                            for c in self._reach(Term(d, pin, kind)):
                                r.setdefault(c, set()).add(d.col)
                reach.append(r)
            best = None
            for c in sorted(set(reach[0]) & set(reach[1])):
                for a in reach[0][c]:
                    for b in reach[1][c]:
                        if a != b and (best is None or abs(a - b) < best[0]):
                            best = (abs(a - b), c, a, b)
            if best is None:
                raise PlaceError("no line for the chain " + " ".join(d.name for d in k.devs) + f" between {ends[0]} and "
                                 f"{ends[1]}: the two nets have no leads in one channel; give its devices columns")
            _, k.chan, a, b = best
            k.cols = (a, b)
            if a > b:      # written from the left end to the right one
                k.devs.reverse()
                k.pins = [(q, p_) for p_, q in reversed(k.pins)]
                k.cols = (b, a)

    def _real(self, c: int) -> bool:
        """Whether the gap below row c is a channel with tracks (not the 30 units to a rail)."""
        return 0 <= c <= self.R - 2 or (c == -1 and self.nt == 0) or (c == self.R - 1 and self.nb == 0)

    def _reach(self, t: Term) -> dict[int, int]:
        """{channel: rows passed on the way} a terminal can drop a straight wire into."""
        r = t.dev.row
        if t.kind == "ctl":
            return {c: 0 for c in (r - 1, r) if self._real(c)}
        if t.kind == "link":
            return {t.dev.link.chan: 0}
        out: dict[int, int] = {}
        if t.kind not in ("top", "bot"):
            return out
        up = t.kind == "top"
        c, n = (r - 1, 0) if up else (r, 0)
        while -1 <= c <= self.R - 1:
            if self._real(c):
                out[c] = n
            beyond = c if up else c + 1
            if not 0 <= beyond < self.R or (t.dev.col, beyond) in self._cell:
                break
            c, n = c + (-1 if up else 1), n + 1
        return out

    def _to_rail(self, t: Term) -> bool:
        rows = range(0, t.dev.row) if t.kind == "top" else range(t.dev.row + 1, self.R)
        return t.kind in ("top", "bot") and all((t.dev.col, r) not in self._cell for r in rows)

    # ------------------------------------------------------------------ one drawing
    def _draw(self, forced: dict[str, str]) -> Sheet:
        self.by_label, self.remarks = {}, []
        devs = self._coldevs()
        terms: dict[str, list[Term]] = {}
        series_nets = {d.nets[d.near]: d for d in self.devs.values() if d.host}
        between: dict[str, tuple[Dev, str, Dev, str]] = {}      # a net inside a chain: its two pins
        for k in self._links:
            for (d1, (_, q1)), (d2, (p2, _)) in zip(zip(k.devs, k.pins), list(zip(k.devs, k.pins))[1:]):
                between[d1.nets[q1]] = (d1, q1, d2, p2)
        for d in self.devs.values():
            for p, n in d.nets.items():
                if d.link:
                    k = d.link
                    first, last = (d is k.devs[0] and p == k.pins[0][0]), (d is k.devs[-1] and p == k.pins[-1][1])
                    terms.setdefault(n, []).append(Term(d, p, "link" if first or last else "other",
                                                        k.cols[0] if first else k.cols[1]))
                    continue
                if d.host:
                    kind = "ctl" if p == d.ctl else "other"
                else:
                    kind = "other" if d.block else "top" if p == d.top else "bot" if p == d.bot else "ctl" if p == d.ctl else "other"
                terms.setdefault(n, []).append(Term(d, p, kind))
        rails = (self.vdd, self.vss)
        label_nets = {**self._bias, **forced}
        # -- which way each gate looks
        side = {d.name: "r" if self._mirror[d.col] else "l" for d in devs}
        for a, b in combinations(sorted((d for d in devs if d.ctl), key=lambda d: d.col), 2):
            if (a.row == b.row and a.col != b.col and a.symref == b.symref and a.nets[a.ctl] != b.nets[b.ctl]
                    and ({a.nets[a.top], a.nets[a.bot]} & {b.nets[b.top], b.nets[b.bot]}) - set(rails)):
                side[a.name], side[b.name] = "l", "r"          # a pair: gates outward
        bus: dict[str, tuple[Dev, Dev]] = {}
        for n, ts in terms.items():
            g = sorted((t.dev for t in ts if t.kind == "ctl"), key=lambda d: d.col)
            if (len(g) == 2 and n not in label_nets and n not in rails and g[0].row == g[1].row
                    and g[0].col != g[1].col and g[0].symref == g[1].symref
                    and any(t.kind in ("top", "bot") and t.dev in g for t in ts)
                    and all((c, g[0].row) not in self._cell for c in range(g[0].col + 1, g[1].col))):
                side[g[0].name], side[g[1].name] = "r", "l"    # a mirror of two: gates facing, one bus
                bus[n] = (g[0], g[1])
        for d in devs:
            want = d.gate or side[d.name]
            base = 1 if d.upside else 0
            d.flip = base
            if d.ctl:
                now = "l" if d.off(d.ctl)[0] < d.off(d.top)[0] else "r"
                d.flip = base if now == want else 1 - base
            elif want == "r":
                d.flip = 1 - base
            if d.gate and d.name in {x.name for pair in bus.values() for x in pair}:
                bus = {n: p for n, p in bus.items() if d not in p}
        for d in self.devs.values():
            if d.host:      # lying on the host's gate line, its near pin toward the gate
                h = d.host
                d.col, d.row, d.flip = h.col, h.row, 0
                left = h.off(h.ctl)[0] < h.off(h.top)[0]
                d.rot = next(r for r in (1, 3) if (geom.rotate(d.sym.pin(d.near).x, d.sym.pin(d.near).y, r, 0)[0] > 0) == left)
                d.dx = h.off(h.ctl)[0] - h.off(h.top)[0] - (1 if left else -1) * (LANE + abs(d.off(d.near)[0]))
            elif d.link:    # lying on the chain's line, its first pin to the left
                i = d.link.devs.index(d)
                pin = d.sym.pin(d.link.pins[i][0])
                d.flip, d.rot = 0, next(r for r in (1, 3) if geom.rotate(pin.x, pin.y, r, 0)[0] < 0)
            elif not d.block:
                d.dx = -d.off(d.top)[0]
        # -- the plan: a trunk per net (or per diode of a label net), labels for the rest
        routes: list[Route] = []
        loose: dict[str, list[Term]] = {}
        port_home: dict[str, Route | Term | None] = {}
        for n, ts in terms.items():
            if n in rails or n in series_nets or n in between:
                continue
            main = [t for t in ts if t.kind != "other"]
            loose[n] = [t for t in ts if t.kind == "other"]
            port = self._ports.get(n)
            if n in label_nets:
                self.by_label[n] = label_nets[n]
                by_col: dict[int, list[Term]] = {}
                for t in main:
                    by_col.setdefault(t.dev.col, []).append(t)
                for group in by_col.values():
                    r = self._trunk(n, group, None) if len(group) > 1 else None
                    if r:
                        r.tap = True
                        routes.append(r)
                    loose[n] += [t for t in group if r is None or t not in r.terms]
            else:
                if n in bus:
                    keep = next(t.dev for t in main if t.kind != "ctl" and t.dev in bus[n])
                    main = [t for t in main if not (t.kind == "ctl" and t.dev in bus[n] and t.dev is not keep)]
                alone = port and len(main) == 1 and main[0].kind == "ctl"
                r = None if alone else self._trunk(n, main, port)
                if alone or (r is None and port and len(main) == 1):
                    port_home[n] = main[0]              # an input straight into its gate: the pin on the stub
                elif r is None:
                    loose[n] += main
                    if len(main) > 1:
                        self.by_label[n] = "no channel that two of its terminals reach"
                    elif main and not loose[n][:-1]:
                        self.by_label[n] = "it has one terminal"
                else:
                    r.bus = bus.get(n)
                    routes.append(r)
                    left = [t for t in main if t not in r.terms]
                    loose[n] += left
                    if left:
                        self.by_label[n] = "wired, but " + " ".join(f"{t.dev.name}.{t.pin}" for t in left) + \
                                           " is out of the trunk's reach"
            side = [t for t in ts if t.kind == "other"]
            if side:        # a block's pins and body pins carry labels; say so with the rest
                why = " ".join(f"{t.dev.name}.{t.pin}" for t in side) + \
                      (" on a block" if any(t.dev.block for t in side) else " (body)")
                self.by_label[n] = self.by_label[n] + "; " + why if n in self.by_label else why
            if port and n not in port_home:
                on = [r for r in routes if r.net == n]
                port_home[n] = on[0] if on else None
                if on:
                    on[0].port = port
        for k in self._links:
            routes.append(Route("", k.chan, [], link=k))
        # -- columns: each as wide as its devices, their texts and their labels
        self._orient_x(devs, loose, port_home, routes)
        # -- tracks and rows
        self._tracks(routes)
        # -- write
        return self._emit(terms, routes, loose, port_home, bus, series_nets, between)

    def _trunk(self, net: str, ts: list[Term], port: str | None) -> Route | None:
        reach = {id(t): self._reach(t) for t in ts}
        best = None
        for c in sorted({c for r in reach.values() for c in r}):
            on = [t for t in ts if c in reach[id(t)]]
            score = (len(on), -sum(reach[id(t)][c] for t in on))
            if best is None or score > best[0]:
                best = (score, c, on)
        if best is None or (len(best[2]) < 2 and not (port and best[2])):
            return None
        return Route(net, best[1], best[2])

    def _orient_x(self, devs: list[Dev], loose: dict[str, list[Term]], port_home: dict, routes: list[Route]) -> None:
        """Column positions from what each column holds."""
        ncol = len(self._cols)
        left, right = [60.0] * ncol, [60.0] * ncol
        labelled = {(t.dev.name, t.pin): n for n, ts in loose.items() for t in ts}
        for n, home in port_home.items():
            if isinstance(home, Term):
                labelled[(home.dev.name, home.pin)] = n + "    "     # a pin symbol is wider than a label
        for d in self.devs.values():
            if d.link:
                continue
            box = self._box(d)
            lo, hi = -(d.dx + box[0]), d.dx + box[2]
            for pin in d.nets:
                px = d.dx + d.off(pin)[0]
                if (d.name, pin) in labelled:
                    w = _tw(labelled[(d.name, pin)]) + (STUB if pin == d.ctl or d.block else 0)
                elif pin == d.ctl:
                    w = LANE + 20
                else:
                    continue
                if self._pin_side(d, pin) == "l":
                    lo = max(lo, w - px)
                else:
                    hi = max(hi, px + w)
            left[d.col], right[d.col] = max(left[d.col], lo), max(right[d.col], hi)
        self.cx = [0.0] * ncol
        for i in range(1, ncol):
            self.cx[i] = _grid(self.cx[i - 1] + right[i - 1] + COL_GAP + left[i])
        for k in self._links:      # room for each chain between the columns it joins
            a, b = k.cols
            short = k.length() + 2 * LINK_GAP + 40 - (self.cx[b] - self.cx[a])
            if short > 0:
                for i in range(b, ncol):
                    self.cx[i] += _grid(short)
        for d in self.devs.values():
            if not d.link:
                d.x = self.cx[d.col] + d.dx
        for k in self._links:
            a, b = k.cols
            x = _grid((self.cx[a] + self.cx[b] - k.length()) / 2, step=10)
            for d, (pa, pb) in zip(k.devs, k.pins):
                d.x = x - d.off(pa)[0]
                x = d.x + d.off(pb)[0] + LINK_GAP
        # where each trunk starts and ends, and where its port pin goes
        for r in routes:
            if r.link:
                r.x1, r.x2 = self.cx[r.link.cols[0]], self.cx[r.link.cols[1]]
                continue
            r.x1, r.x2, end = self._span(r.terms, r.port)
            if r.port and end is None:
                r.port, port_home[r.net] = None, None       # no free end: the pin goes to the sheet's edge
            elif r.port:
                r.pin_x, r.pin_flip = end
            real = [t for t in r.terms if t.kind != "link"]
            above = any(t.dev.row <= r.chan for t in real)
            below = any(t.dev.row > r.chan for t in real)
            r.group = 0 if above and not below else 2 if below and not above else 1
            if len(real) < len(r.terms):
                r.group = 1
        edge_names = [n for n, home in port_home.items() if home is None] + [self.vdd, self.vss]
        self.x_left = _grid(-left[0] - 60 - max(_tw(n) for n in edge_names) - 60, up=False)
        self.x_right = _grid(self.cx[-1] + right[-1] + 60)

    def _span(self, ts: list[Term], port: str | None) -> tuple[float, float, tuple[float, int] | None]:
        """Where a trunk over these terminals starts and ends, and (x, flip) of its port pin: an
        output leaves to the right and an input comes from the left (the other way round in
        mirrored columns), from an end that is not a gate with its device in the way."""
        xs = {self._attach_x(t): t for t in ts}
        x1, x2 = min(xs), max(xs)
        if not port:
            return x1, x2, None
        mirrored = all(self._mirror[t.dev.col] for t in ts)
        to_left = (port != "opin") != mirrored
        for left in (to_left, not to_left):
            t = xs[x1 if left else x2]
            axis = self.cx[t.dev.col]
            if t.kind == "ctl" and (axis < x1 if left else axis > x2):
                continue                                    # the gate's own device stands beyond this end
            x = x1 - PORT_EXT if left else x2 + PORT_EXT
            flip = 1 if left == (port == "opin") else 0
            return min(x1, x), max(x2, x), (x, flip)
        return x1, x2, None

    def _box(self, d: Dev) -> geom.BBox:
        """The device's body and texts as it is turned, around its origin (text sizes estimated)."""
        s = Sheet(header="")
        s.inst(d.symref, d.name, 0, 0, d.rot, d.flip, d.attrs)
        p = geom.Placed(schfile.parse(s.dumps())[0], d.sym)
        box = p.bbox() or (0, 0, 0, 0)
        for _, tb in p.text_boxes():
            box = geom.bbox_union(box, tb)
        return box

    def _upright(self, d: Dev, pin: str) -> int:
        """-1 for a pin on the top of a block, 1 for one on its bottom, 0 for a side pin: the way
        its lead points as the block is turned (read from the symbol's drawing)."""
        way = geom.turned(d.sym.lead(pin) if d.sym else None, d.rot, d.flip)
        return -1 if way == "up" else 1 if way == "down" else 0

    def _pin_side(self, d: Dev, pin: str) -> str:
        """Which way a label on this pin points: away from the device."""
        if d.block:
            box = d.sym.graphics or (0, 0, 0, 0)
            mid = geom.rotate((box[0] + box[2]) / 2, (box[1] + box[3]) / 2, d.rot, d.flip)[0]
            return "l" if d.off(pin)[0] < mid else "r"
        if d.host:
            return "l" if d.dx < 0 else "r"
        if d.link:
            return "l" if d.off(pin)[0] < 0 else "r"
        ax = d.off(d.top)[0]
        px = d.off(pin)[0]
        if px != ax:
            return "l" if px < ax else "r"
        return "l" if d.ctl and d.off(d.ctl)[0] > ax else "r"

    def _lane(self, d: Dev) -> float:
        gx = d.x + d.off(d.ctl)[0]
        return gx + (LANE if gx > self.cx[d.col] else -LANE)

    def _attach_x(self, t: Term) -> float:
        return self._lane(t.dev) if t.kind == "ctl" else self.cx[t.acol if t.kind == "link" else t.dev.col]

    def _tracks(self, routes: list[Route]) -> None:
        """Give every trunk a track of its channel, then every row its height on the sheet."""
        chans = [c for c in range(-1, self.R) if self._real(c)]
        count: dict[int, int] = {}
        for c in chans:
            used: dict[int, list[list[tuple[float, float]]]] = {0: [], 1: [], 2: []}
            mine = sorted((r for r in routes if r.chan == c), key=lambda r: (r.link is not None, r.x1, r.x2))
            for r in mine:
                rows = used[r.group]
                if r.link:      # a line of its own, with the tracks its devices' texts cover kept free
                    boxes = [self._box(d) for d in r.link.devs]
                    over, under = (max(1, -(-(v + 10) // TRACK) - 1) for v in
                                   (max(-b[1] for b in boxes), max(b[3] for b in boxes)))
                    rows += [[(float("-inf"), float("inf"))] for _ in range(int(over + 1 + under))]
                    r.track = len(rows) - 1 - int(under)
                    continue
                for i, row in enumerate(rows):
                    if all(r.x2 + TRACK <= a or b + TRACK <= r.x1 for a, b in row):
                        break
                else:
                    rows.append([])
                    i = len(rows) - 1
                rows[i].append((r.x1, r.x2))
                r.track = i
            n0, n1, n2 = (len(used[g]) for g in (0, 1, 2))
            k = max(2, n0 + n1 + n2)
            for r in mine:
                r.track = r.track if r.group == 0 else n0 + r.track if r.group == 1 else k - 1 - r.track
            count[c] = k
        devs = self._coldevs()
        hup = [max((-d.off(d.top)[1] for d in devs if d.row == r), default=30) for r in range(self.R)]
        hdn = [max((d.off(d.bot)[1] for d in devs if d.row == r), default=30) for r in range(self.R)]
        edge: dict[int, float] = {}
        y = 0.0
        self.y_vdd = 0.0

        def channel(c: int, y: float) -> float:
            edge[c] = y
            return y + 2 * EDGE + TRACK * (count[c] - 1)

        y = channel(-1, y) if self._real(-1) else y + RAIL_GAP
        self.row_y = []
        for r in range(self.R):
            self.row_y.append(y + hup[r])
            y = self.row_y[r] + hdn[r]
            if r < self.R - 1:
                y = channel(r, y)
        y = channel(self.R - 1, y) if self._real(self.R - 1) else y + RAIL_GAP
        self.y_vss = y
        for r in routes:
            r.y = edge[r.chan] + EDGE + TRACK * r.track
        for d in self.devs.values():
            if not d.link:
                d.y = _grid((self.y_vdd + self.y_vss) / 2) if d.block else self.row_y[d.row]
        for d in self.devs.values():
            if d.host:
                d.y = d.host.at(d.host.ctl)[1]
        for r in routes:
            if r.link:
                r.link.y = r.y
                for d in r.link.devs:
                    d.y = r.y

    # ------------------------------------------------------------------ writing the sheet
    def _emit(self, terms: dict[str, list[Term]], routes: list[Route], loose: dict[str, list[Term]],
              port_home: dict, bus: dict[str, tuple[Dev, Dev]], series_nets: dict[str, Dev],
              between: dict[str, tuple[Dev, str, Dev, str]]) -> Sheet:
        cv = Canvas()
        wires, points, boxes, fits, commit = cv.wires, cv.points, cv.boxes, cv.fits, cv.commit
        labels: list[tuple[float, float, str, int, int, bool]] = []
        pins: dict[str, tuple[str, float, float, int]] = {}
        for d in self.devs.values():
            for p, n in d.nets.items():
                points[d.at(p)] = n

        for d in self.devs.values():
            if d.block and d.sym.graphics:
                g = d.sym.graphics
                boxes.append(geom.bbox_of([geom.place(x, y, d.x, d.y, d.rot, d.flip) for x in g[0::2] for y in g[1::2]]))

        def label(net: str, x: float, y: float, flip: int, on_wire: bool = False) -> bool:
            if not fits(net, pts=[(x, y)]):
                return False
            commit(net, pts=[(x, y)])
            labels.append((x, y, net, flip, 0, on_wire))
            return True

        def stub(t: Term, net: str, pin_kind: str | None = None) -> None:
            """A terminal that goes by label: a stub away from the device, the label at its end.
            pin_kind puts the port pin there instead."""
            d, (x, y) = t.dev, t.dev.at(t.pin)
            out = self._pin_side(d, t.pin)
            if t.kind in ("top", "bot"):
                end = (x, y + (-20 if t.kind == "top" else 20))
            elif d.block and self._upright(d, t.pin):    # a pin on the top or bottom of a block: along its lead
                end = (x, y + self._upright(d, t.pin) * STUB)
            elif t.kind == "ctl" or d.block:
                end = (x + (STUB if out == "r" else -STUB), y)
            else:
                end = (x, y)
            seg = [(x, y, *end)] if end != (x, y) else []
            if not fits(net, seg, [end]):
                seg, end = [], (x, y)
            commit(net, seg, [end])
            if pin_kind:
                pins[net] = (pin_kind, *end, 1 if out == "r" else 0)
            else:
                labels.append((*end, net, 1 if out == "r" else 0, 0, False))

        legs: dict[str, tuple[float, bool]] = {}    # device on a rail -> x, whether on the lower rail
        rail_x: dict[str, list[float]] = {self.vdd: [], self.vss: []}
        # rails first: they are long, and everything else must stay off them
        for n, ry in ((self.vdd, self.y_vdd), (self.vss, self.y_vss)):
            for t in terms.get(n, []):
                x, y = t.dev.at(t.pin)
                good = (t.kind == "top" and n == self.vdd) or (t.kind == "bot" and n == self.vss)
                if good and self._to_rail(t) and fits(n, [(x, y, x, ry)]):
                    commit(n, [(x, y, x, ry)])
                    rail_x[n].append(x)
                    legs[t.dev.name] = (x, n == self.vss)
                elif t.kind == "other" and self._tied(t, n, commit):
                    pass
                else:
                    stub(t, n)
        for n, ry in ((self.vdd, self.y_vdd), (self.vss, self.y_vss)):
            if rail_x[n]:
                commit(n, [(self.x_left, ry, max(rail_x[n]), ry)])
            if n in terms or n in self._ports:
                pins[n] = ("iopin", self.x_left, ry, 1)
                commit(n, pts=[(self.x_left, ry)])
        # a device in series with a gate: the short wire between them carries the net's name
        for n, d in series_nets.items():
            (x1, y), (x2, _) = d.host.at(d.host.ctl), d.at(d.near)
            commit(n, [(x1, y, x2, y)], [((x1 + x2) / 2, y)])
            labels.append(((x1 + x2) / 2, y, n, 0, 1, False))
        for n, (d1, q1, d2, p2) in between.items():      # inside a chain, the same
            (x1, y), (x2, _) = d1.at(q1), d2.at(p2)
            commit(n, [(x1, y, x2, y)], [((x1 + x2) / 2, y)])
            labels.append(((x1 + x2) / 2, y, n, 0, 1, False))
        # trunks, taps before the long ones so a diode's L stays next to its device
        for r in sorted((r for r in routes if not r.link), key=lambda r: (not r.tap, r.x2 - r.x1)):
            tries = [(r.terms, r.x1, r.x2, (r.pin_x, r.pin_flip) if r.port else None, r.bus)]
            by_col: dict[int, list[Term]] = {}
            for t in r.terms:
                by_col.setdefault(t.dev.col, []).append(t)
            leg = max(by_col.values(), key=len)
            if len(leg) < len(r.terms) and (len(leg) > 1 or r.port):
                x1, x2, end = self._span(leg, r.port)
                if end or not r.port:
                    tries.append((leg, x1, x2, end, None))
            segs: list[connect.Seg] = []
            port_y, span = r.y, None
            for ts, x1, x2, end, with_bus in tries:
                shapes = self._trunk_shapes(r, ts, x1, x2, end, with_bus)
                shape = next((s for s in shapes if fits(r.net, s[0], [(end[0], s[1])] if end else [])), None)
                if shape:
                    segs, port_y, span = shape
                    break
            else:
                ts, with_bus = [], None
            left_out = [t for t in r.terms if t not in ts]
            if r.bus and not with_bus:
                left_out += [t for t in terms[r.net] if t.kind == "ctl" and t.dev in r.bus and t not in r.terms]
            if left_out:
                loose[r.net] += left_out
                self.by_label.setdefault(r.net, "its trunk would touch another net or cross a block" if not ts else
                                         "wired in its column; " + " ".join(f"{t.dev.name}.{t.pin}" for t in left_out)
                                         + " by label, because the trunk there would touch another net or cross a block")
            if not ts:
                if port_home.get(r.net) is r:
                    port_home[r.net] = None
                continue
            r.terms, r.x1, r.x2 = ts, x1, x2
            commit(r.net, segs)
            if r.port and end:
                pins[r.net] = (r.port, end[0], port_y, end[1])
                commit(r.net, pts=[(end[0], port_y)])
            elif r.tap:
                outer = r.x1 if any(t.kind == "ctl" and self._lane(t.dev) == r.x1 for t in r.terms) else r.x2
                label(r.net, outer, r.y, 0 if outer == r.x1 else 1) or label(r.net, (r.x1 + r.x2) / 2, r.y, 1, True)
            else:
                self._name_trunk(r, label, span)
        # labels: every terminal no wire reached
        for n, ts in loose.items():
            home = port_home.get(n, "none")
            for t in ts:
                if t.kind == "other" and self._tied(t, n, commit):
                    continue
                stub(t, n)
            if isinstance(home, Term):
                stub(home, n, self._ports[n])
        # ports that sit on no wire: a pin at the sheet's edge with its label
        y_free = self.y_vdd + 80
        for n, kind in self._ports.items():
            if n in pins:
                continue
            if n not in terms:
                self.remarks.append(f"port {n} is connected to nothing")
            x = self.x_right if kind == "opin" else self.x_left
            far = x - 60 if kind == "opin" else x + 60       # the stub's other end, where the label sits
            ys = [t.dev.at(t.pin)[1] for t in terms.get(n, []) if t.kind == "ctl"] or [y_free]
            y = ys[0]
            while (not fits(n, [(x, y, far, y)], [(x, y), (far, y)])
                   or any(px == x and abs(y - py) < 40 for _, px, py, _ in pins.values())):
                y += 40
            y_free = max(y_free, y + 40)
            pins[n] = (kind, x, y, 0)
            commit(n, [(x, y, far, y)], [(x, y), (far, y)])
            labels.append((far, y, n, 0 if kind == "opin" else 1, 0, False))
        # the sheet, instances in the order described
        s = Sheet()
        right = max([v for _, w in wires for v in (w[0], w[2])] + [x for _, x, _, _ in pins.values()]
                    + [lab[0] for lab in labels] + [d.at(p)[0] for d in self.devs.values() for p in d.nets])
        s.notes(self._notes, (self.x_left, self.y_vdd, right, self.y_vss), self._title)
        for n in [self.vdd, self.vss] + [n for n in self._ports if n not in (self.vdd, self.vss)]:
            if n in pins:
                kind, x, y, flip = pins[n]
                s.pin(kind, x, y, n, flip=flip)
        for d in self.devs.values():
            s.inst(d.symref, d.name, d.x, d.y, d.rot, d.flip, d.attrs)
        for _, w in wires:
            s.wire(*w)
        for x, y, n, flip, rot, on_wire in labels:
            s.lab(x, y, n, flip=flip, rot=rot, wire=on_wire)
        for name, (x, below) in legs.items():
            if self._cur.get(name) is not None:
                s.leg(x, self.y_vss if below else self.y_vdd, self._cur[name], below=below)
        missing = [n for n in legs if n not in self._cur] if self.static else []
        if missing:
            self.remarks.append("legs without a current: " + " ".join(missing) + "  (where a leg carries a static "
                                "current: currents(NAME=\"2 uA\"); where it carries none: currents(NAME=None), or "
                                "Cell(..., static=False) for a cell without any. No zeros)")
        stray = [n for n in self._cur if n not in legs]
        if stray:
            self.remarks.append("currents() names devices that are on no rail: " + " ".join(stray))
        for name, members, forced_props in self._groups:
            s.group(name, members, forced_props)
        return s

    def _tied(self, t: Term, net: str, commit) -> bool:
        """A body pin on the lead axis whose net is a lead's: the stub along the lead, no label."""
        d = t.dev
        if d.block or d.off(t.pin)[0] != d.off(d.top)[0]:
            return False
        for lead in (d.bot, d.top):
            if d.nets[lead] == net:
                commit(net, [(*d.at(t.pin), *d.at(lead))])
                return True
        return False

    def _trunk_shapes(self, r: Route, ts: list[Term], x1: float, x2: float, end, with_bus):
        """The wires of a trunk over these terminals, best first: (segments, the y of its port
        pin, the stretch that carries the net's name or None for all of it).

        Where a lead from above and a lead from below meet the trunk on one vertical line and the
        trunk goes on to both sides, four wires would meet in one point, which reads as a
        crossing. The side with fewer terminals then runs 20 units higher or lower and joins the
        same vertical line: two T junctions. The plain trunk follows as the fallback."""
        joins = []                                   # per terminal: its wires up to the vertical, that vertical's x, where it starts
        for t in ts:
            x, y = t.dev.at(t.pin)
            if t.kind == "ctl":
                lane = self._lane(t.dev)
                joins.append(([(x, y, lane, y)], lane, y))
            elif t.kind == "link":
                joins.append(([(x, y, self.cx[t.acol], y)], self.cx[t.acol], y))
            else:
                joins.append(([], x, y))
        extra = [(*with_bus[0].at(with_bus[0].ctl), *with_bus[1].at(with_bus[1].ctl))] if with_bus else []

        def shape(trunk, y_at):
            segs = trunk + extra
            for pre, ax, y in joins:
                segs += pre + [(ax, y, ax, y_at(ax))]
            return [s for s in segs if s[:2] != s[2:]]

        sides: dict[float, set[bool]] = {}
        for _, ax, y in joins:
            sides.setdefault(ax, set()).add(y < r.y)
        four = [ax for ax, s in sides.items() if len(s) == 2 and x1 < ax < x2]
        if len(four) == 1 and not r.tap:
            xc = four[0]
            left = sum(ax < xc for _, ax, _ in joins) + bool(end and end[0] < xc)
            right = sum(ax > xc for _, ax, _ in joins) + bool(end and end[0] > xc)
            shift_left = left < right or (left == right and (not end or end[0] < xc))
            def room(dy):        # how far the vertical on that side of the trunk runs: the longer one first
                return min(abs(y - r.y) for _, ax, y in joins if ax == xc and (y < r.y) == (dy < 0))
            for dy in sorted((-20, 20), key=room, reverse=True):
                y2 = r.y + dy
                if room(dy) <= 20:       # the vertical must pass y2, not end on it
                    continue
                shifted = (lambda ax: ax < xc) if shift_left else (lambda ax: ax > xc)
                trunk = [(x1, y2, xc, y2), (xc, r.y, x2, r.y)] if shift_left else [(x1, r.y, xc, r.y), (xc, y2, x2, y2)]
                yield (shape(trunk, lambda ax: y2 if shifted(ax) else r.y), y2 if end and shifted(end[0]) else r.y,
                       (xc, x2) if shift_left else (x1, xc))
        yield shape([(x1, r.y, x2, r.y)], lambda ax: r.y), r.y, None

    def _name_trunk(self, r: Route, label, span: tuple[float, float] | None = None) -> None:
        """The net's name on its trunk (on the stretch `span` of it, when one side runs off the
        track), clear of the wires that cross it."""
        a, b = span or (r.x1, r.x2)
        xs = sorted({a, b} | {x for x in (self._attach_x(t) for t in r.terms) if a <= x <= b})
        if r.x1 == r.x2:
            t = r.terms[0]
            y0 = t.dev.at(t.pin)[1]
            side = 0 if self._mirror[t.dev.col] else 1
            for dy in (10, 20):
                if label(r.net, r.x1, r.y - dy if y0 < r.y else r.y + dy, side):
                    return
            return
        gaps = sorted(zip(xs, xs[1:]), key=lambda g: g[0] - g[1])
        for a, b in gaps:
            for x in (_grid((a + b) / 2), _grid((a + b) / 2) - 20, _grid((a + b) / 2) + 20):
                if a < x < b and label(r.net, x, r.y, 0, True):
                    return

    def _write_symbol(self, path: str) -> None:
        """A box symbol from the ports: inputs left, outputs right, the upper rail on top, bias
        and the lower rail below."""
        ports = {self.vdd: "iopin", self.vss: "iopin", **self._ports}
        used = {n for d in self.devs.values() for n in d.nets.values()} | set(self._ports)
        sides: dict[str, list[str]] = {"l": [], "r": [], "t": [], "b": []}
        for n, kind in ports.items():
            if n not in used:
                continue
            where = "t" if n == self.vdd else "b" if n == self.vss or n in self._bias else "r" if kind == "opin" else "l"
            sides[where].append(n)
        sides["b"].sort(key=lambda n: n == self.vss)
        hw = max(80, 20 * max(len(sides["t"]), len(sides["b"])) + 20)
        hh = max(60, 20 * max(len(sides["l"]), len(sides["r"])) + 20)
        dirs = {"ipin": "in", "opin": "out", "iopin": "inout"}
        pins = []
        for where, names in sides.items():
            for i, n in enumerate(names):
                o = 40 * i - 20 * (len(names) - 1)
                x, y = {"l": (-hw - 20, o), "r": (hw + 20, o), "t": (o, -hh - 20), "b": (o, hh + 20)}[where]
                pins.append((n, dirs[ports[n]], x, y, where))
        schfile.write_sym(path, self.name, [], pins, hw, hh)
