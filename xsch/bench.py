"""Bench template: the testbench sheet of CONVENTIONS.md, drawn from the bench's netlist.

    b = Bench("tb_ota")
    b.dut("x1", "mylib/ota", INN="OUT", VDD="VDD_DUT", VSS="0")   # pin=net; a pin not named is on
    b.devices('''                                                 # the net of its own name
        VSUP  V VDD 0        value={vsup}
        VDUT  V VDD VDD_DUT  value=0 savecurrent=true
        IB    I VDD IB       value={ib}
        VIN   V INP 0        value="dc {vcm} ac 1"
        CL    C OUT 0        value={cl}
        ILOAD I OUT 0        value={iload}
    ''')
    b.params(vsup=5, vcm=2.5, ib="5u", cl="2p", iload=0)
    b.code("SIM", ".control\\nsave all\\nop\\nwrite tb_ota.raw\\n.endc")   # the raw file: for Op Annotate
    print(b.write("lib/mylib"))

The DUT stands in the middle as its symbol is drawn, and where an element goes follows from what
it connects; the sides of the DUT's pins are read from its symbol.
  meter     alone with a top pin on one net: stands on that pin, the wire between them named.
  supply    between ground, the nets the top and bottom pins need, and each other: one row at
            the left, under the supply wire. A bias source's other lead runs below to its pin,
            a bottom pin or a left one.
  bias      from a bottom pin's net to ground: under that pin when it is alone there and has the
            room, else in a row under the stimulus, wired below in the order of the pins.
  stimulus  on the net of a left pin, to ground: under the pin's line. Sources in series down
            to ground stand as one stack; R, C or L in series with the line lies on it; two
            lines that reach one net (a common-mode source under two inputs) are joined below.
  load      the same at a right pin.
  loop      a right pin and a left pin on one net, or elements between their nets: drawn around
            the bottom, the elements lying on the bottom run.
  aside     whatever fits none of these: at the right, every lead with a label.
Ground is a ground symbol under every lead that goes there. Every other net is wired and named
once; a terminal no wire of the template reaches gets a label, and the report says which. The
drawing's own connectivity (xsch.connect) must equal the description, as with Cell.
Instances are written in the order described (dut() and devices() calls in netlist order).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from . import connect, geom, schfile
from .place import Canvas, Cell, Dev, PlaceError, _grid, _tw
from .schfile import Sheet

NAME_WIRE = 60   # a wire with a name beside it: a meter to its pin
TEE = 40         # the DUT's pins to a loop's vertical
DROP = 40        # a line to the lead of what stands under it
JOIN = 40        # between the elements of a stack; a track to the next
GAP = 20         # between one column's texts and the next column
SOURCES = ("vsource", "isource")
ZONES = ("supply", "meter", "bias", "stimulus", "load", "series", "loop", "aside")


@dataclass(eq=False)
class Col:
    """Elements standing under a line (or one standing over it), from the line outward."""
    devs: list[tuple[Dev, str]]          # (element, its pin toward the line)
    end: str                             # the net at the far end
    up: bool = False
    x: float = 0.0
    lo: float = 0.0                      # what it takes left and right of its axis
    hi: float = 0.0


@dataclass(eq=False)
class Join:
    """Columns of one side whose far ends are one net: joined below, with the element from that
    net to ground (a common-mode source) standing under the outermost."""
    net: str
    cols: list[Col]
    dev: Dev | None = None
    y: float = 0.0


@dataclass(eq=False)
class Stretch:
    """A line's run on one net; an element lying at its outer end leads to the next stretch."""
    net: str
    cols: list[Col] = field(default_factory=list)
    series: tuple[Dev, str] | None = None


@dataclass(eq=False)
class Line:
    pin: str
    side: str
    x0: float
    y: float
    segs: list[Stretch]
    loops: list["Loop"] = field(default_factory=list)
    tee: dict[int, float] = field(default_factory=dict)      # id(loop) -> x of its vertical
    feed: float | None = None        # x where a wire from the supply row comes up into the line


@dataclass(eq=False)
class Loop:
    r: Line
    l: Line
    rungs: list[list[tuple[Dev, str, str]]]      # each from the right net: (element, pin toward it, pin away)
    ys: list[float] = field(default_factory=list)
    need: float = 0.0


def _other(d: Dev, pin: str) -> str:
    return d.leads[1] if pin == d.leads[0] else d.leads[0]


class Bench(Cell):
    def __init__(self, name: str, pdk=None, gnd: str = "0", cache: geom.SymbolCache | None = None):
        super().__init__(name, pdk, vdd="", vss=gnd, cache=cache)
        self.gnd = gnd
        self._dut = ""
        self.zone: dict[str, str] = {}       # element -> where it was put (after build)

    # ------------------------------------------------------------------ the description
    def dut(self, name: str, symref: str, nets: dict[str, str] | None = None,
            attrs: dict[str, str] | None = None, **pin_nets: str) -> None:
        """The cell under test: PIN=net for every pin whose net is not the pin's own name."""
        if self._dut:
            raise PlaceError(f"{name}: the DUT is {self._dut} already; describe another sub-cell with block()")
        self.block(name, symref, {**(nets or {}), **pin_nets}, attrs)
        self._dut = name

    def code(self, name: str, text: str) -> None:
        """Simulator text shown on the sheet (devices/code_shown), netlisted as written."""
        self.dev(name, "devices/code_shown", {}, {"only_toplevel": "false", "value": text.strip("\n")})

    def params(self, **values) -> None:
        """One .param line per value, in a code block named PARAMS: what {name} values refer to."""
        self.code("PARAMS", "\n".join(f".param {k}={v}" for k, v in values.items()))

    def corner(self, corner: str = "tt") -> None:
        """The PDK's model corner block (the PDK module names its symbol)."""
        spec = getattr(self.pdk, "CORNER", None)
        if not spec:
            raise PlaceError("corner(): the bench has no PDK module that names a corner symbol; add the "
                             "model lines with code()")
        self.dev("CORNER", spec, {}, {"only_toplevel": "false", "corner": corner})

    # ------------------------------------------------------------------ the result
    def write(self, lib_dir: str, layout: str = "flat") -> str:
        """Build, write <lib>/<bench>.sch and return the short report. A bench has no symbol."""
        sheet = self.sheet or self.build()
        sch, _ = schfile.cell_paths(os.path.abspath(lib_dir), self.name, layout)
        sheet.write(sch)
        return "\n".join([f"wrote {os.path.relpath(sch)}"] + self.report())

    def report(self) -> list[str]:
        dut = self.devs[self._dut]
        by_zone = {z: [n for n, where in self.zone.items() if where == z] for z in ZONES}
        parts = [f"{z} {' '.join(names)}" for z, names in by_zone.items() if names]
        parts += [f"loop: a wire on {lp.r.segs[0].net}" for lp in self.loops if [] in lp.rungs]
        nets = {n for d in self.devs.values() for n in d.nets.values()} - {self.gnd}
        lab = [n for n in self.by_label if n != self.gnd]
        out = [f"placed {len(self.zone)} elements around {dut.name} ({dut.symref}): " + "; ".join(parts),
               f"{len(nets)} nets, {len(nets) - len(lab)} wired, {len(lab)} by label; the drawing's "
               "connectivity is the description's"]
        if self.by_label:
            out.append("by label: " + "; ".join(f"{n} ({w})" for n, w in sorted(self.by_label.items())))
        return out + self.remarks

    # ------------------------------------------------------------------ preparation
    def _prepare(self) -> None:
        if self.cache is None:
            from . import config
            st = config.load()
            self.cache = geom.SymbolCache(st.libs, config.read_defs(st.defs))
        if not self._dut:
            raise PlaceError("no DUT: call dut(name, symbol, PIN=net, ...)")
        if self.cache.get("devices/gnd") is None:
            raise PlaceError("symbol devices/gnd not found (xsch.ini names the library registry)")
        self._elem: set[str] = set()
        for d in self.devs.values():
            d.sym = self.cache.get(d.symref)
            if d.sym is None:
                raise PlaceError(f"{d.name}: symbol {d.symref} not found (xsch.ini names the library registry)")
            have = [p.name for p in d.sym.pins]
            if d.name == self._dut:
                for p in have:
                    d.nets.setdefault(p, p)
            for p in d.nets:
                if p not in have:
                    raise PlaceError(f"{d.name}: {d.symref} has no pin {p}; its pins are {' '.join(have)}")
            for p in have:
                if p not in d.nets:
                    raise PlaceError(f"{d.name}: no net given for pin {p} of {d.symref}")
            if not d.block and len(have) == 2:
                a, b = sorted(d.sym.pins, key=lambda p: p.y)
                if a.x == b.x and a.y != b.y:
                    d.leads = (a.name, b.name)
                    self._elem.add(d.name)
        if not self.devs[self._dut].sym.pins:
            raise PlaceError(f"{self._dut}: {self.devs[self._dut].symref} has no pins")
        self._side = self._sides(self.devs[self._dut])

    @staticmethod
    def _sides(d: Dev) -> dict[str, str]:
        """Which edge of its symbol each pin leaves from: L, R, T or B."""
        pins = d.sym.pins
        g = d.sym.graphics or (0, 0, 0, 0)
        x1, x2 = min([g[0]] + [p.x for p in pins]), max([g[2]] + [p.x for p in pins])
        y1, y2 = min([g[1]] + [p.y for p in pins]), max([g[3]] + [p.y for p in pins])
        out = {}
        for p in pins:
            dist = {"L": p.x - x1, "R": x2 - p.x, "T": p.y - y1, "B": y2 - p.y}
            out[p.name] = min(dist, key=dist.get)
        return out

    def _beside(self, pin: str, pin_xy: dict) -> list[float]:
        """Where the other pins of the DUT's same edge that get a wire stand."""
        nets = self.devs[self._dut].nets
        return [x for q, (x, _) in pin_xy.items() if q != pin and self._side[q] == self._side[pin]
                and nets[q] != self.gnd]

    def _stand(self, d: Dev, top: str) -> None:
        d.rot, d.flip = 0, 0
        if d.off(top)[1] > d.off(_other(d, top))[1]:
            d.rot, d.flip = 2, 1
        d.top, d.bot = top, _other(d, top)

    def _lie(self, d: Dev, left: str) -> None:
        pin = d.sym.pin(left)
        d.flip, d.rot = 0, next(r for r in (1, 3) if geom.rotate(pin.x, pin.y, r, 0)[0] < 0)
        d.top, d.bot = "", ""

    # ------------------------------------------------------------------ what goes where
    def _classify(self, forced: dict[str, str]) -> None:
        G, dut, side = self.gnd, self.devs[self._dut], self._side
        elems = [d for d in self.devs.values() if d.name in self._elem]
        on: dict[str, list[tuple[Dev, str]]] = {}
        for d in self.devs.values():
            for p, n in d.nets.items():
                on.setdefault(n, []).append((d, p))
        zone: dict[str, str] = {}
        pins = sorted(dut.sym.pins, key=lambda p: (p.y, p.x))

        def usable(n: str) -> bool:
            return n != G and n not in forced

        def far(e: Dev, n: str) -> str:
            a, b = (e.nets[p] for p in e.leads)
            return b if a == n else a

        def pin_on(e: Dev, n: str) -> str:
            return next(p for p in e.leads if e.nets[p] == n)

        # an element alone with a top pin is a meter; alone with a bottom pin and on ground, a bias source
        self.top: dict[str, Dev] = {}
        self.under: dict[str, Dev] = {}
        spans: list[tuple[float, float]] = []       # what stands under the bottom pins takes this much
        for p in sorted(pins, key=lambda p: p.x):
            n = dut.nets[p.name]
            users = [d for d, q in on[n] if not (d is dut and q == p.name)]
            if side[p.name] not in "TB" or not usable(n) or len(users) != 1 or users[0].name not in self._elem \
                    or users[0].name in zone:
                continue
            e = users[0]
            if side[p.name] == "T" and far(e, n) not in (G, n):
                self.top[p.name], zone[e.name] = e, "meter"
            elif side[p.name] == "B" and far(e, n) == G:
                self._stand(e, pin_on(e, n))
                box = self._box(e)
                span = (p.x + box[0] - 10, p.x + box[2] + 10)
                others = [q.x for q in pins if q is not p and side[q.name] == "B" and dut.nets[q.name] != G]
                if not any(span[0] < x < span[1] for x in others) and not any(a < span[1] and span[0] < b
                                                                               for a, b in spans):
                    spans.append(span)
                    self.under[p.name], zone[e.name] = e, "bias"
        # the nets the DUT's top and bottom need, and what hangs on them: the supply row
        lr_nets = {dut.nets[p.name] for p in pins if side[p.name] in "LR"}
        r_nets = {dut.nets[p.name] for p in pins if side[p.name] == "R"}
        self.topnets: list[str] = []
        self.botnets: list[str] = []
        for want, into in (("T", self.topnets), ("B", self.botnets)):
            for p in sorted(pins, key=lambda p: p.x):      # the order of the pins is the order of the tracks
                if side[p.name] != want or p.name in self.under:
                    continue
                n = dut.nets[p.name]
                n = far(self.top[p.name], n) if p.name in self.top else n
                if usable(n) and n not in r_nets and n not in self.topnets + self.botnets:
                    into.append(n)
        rails = set(self.topnets + self.botnets)
        grew = True
        while grew:      # a net one element away from them that no left or right pin is on (a filter's far side)
            grew = False
            for e in elems:
                if e.name in zone:
                    continue
                a, b = (e.nets[p] for p in e.leads)
                for x, y in ((a, b), (b, a)):
                    if x in rails and y not in rails and usable(y) and y not in lr_nets:
                        (self.topnets if x in self.topnets else self.botnets).append(y)
                        rails.add(y)
                        grew = True
        self.sup: list[Dev] = []     # under the supply wire
        self.low: list[Dev] = []     # a bottom pin's source to ground: the row under the stimulus
        for e in elems:
            a, b = (e.nets[p] for p in e.leads)
            if e.name not in zone and a != b and {a, b} <= rails | {G} and {a, b} & rails:
                if G in (a, b) and (a if b == G else b) in self.botnets:
                    self.low.append(e)
                    zone[e.name] = "bias"
                else:
                    self.sup.append(e)
                    zone[e.name] = "supply"
        self.low.sort(key=lambda e: self.botnets.index(next(n for n in e.nets.values() if n != G)))
        # a line for every net of a left or right pin
        self.lines: dict[tuple[str, str], Line] = {}
        for sd in "LR":
            for p in pins:
                n = dut.nets[p.name]
                if side[p.name] == sd and usable(n) and n not in rails and (sd, n) not in self.lines:
                    self.lines[(sd, n)] = Line(p.name, sd, p.x, p.y, [Stretch(n)])
        lnets = {n for sd, n in self.lines if sd == "L"}
        # loops: a right pin's net and a left pin's, one net or joined by elements in series
        self.loops: list[Loop] = []
        by_pair: dict[tuple[str, str], Loop] = {}

        def loop_of(a: str, b: str) -> Loop:
            if (a, b) not in by_pair:
                lp = by_pair[(a, b)] = Loop(self.lines[("R", a)], self.lines[("L", b)], [])
                self.loops.append(lp)
                lp.r.loops.append(lp)
                lp.l.loops.append(lp)
            return by_pair[(a, b)]

        for sd, a in list(self.lines):
            if sd != "R":
                continue
            if a in lnets:
                loop_of(a, a).rungs.append([])
            for e in elems:
                if e.name in zone or a not in (e.nets[p] for p in e.leads) or far(e, a) == a:
                    continue
                chain, n = [(e, pin_on(e, a), _other(e, pin_on(e, a)))], far(e, a)
                while n not in lnets and usable(n) and n not in rails and n not in lr_nets and len(on[n]) == 2:
                    nxt = next(d for d, _ in on[n] if d is not chain[-1][0])
                    if nxt.name not in self._elem or nxt.name in zone or far(nxt, n) == n:
                        break
                    chain.append((nxt, pin_on(nxt, n), _other(nxt, pin_on(nxt, n))))
                    n = far(nxt, n)
                if n in lnets and n != a:
                    loop_of(a, n).rungs.append(chain)
                    for c in chain:
                        zone[c[0].name] = "loop"
        # what stands on each line; on a net with a pin at either side, at the right (the load)
        order = sorted(self.lines.items(), key=lambda kv: kv[0][0] != "R")
        own = lambda n: usable(n) and n not in rails and n not in lr_nets        # a net of the bench's own
        reach: dict[tuple[str, str], set[str]] = {}      # (side, such a net) -> the lines with an element to it
        for (sd, a), ln in order:
            for e in elems:
                if e.name not in zone and a in (e.nets[p] for p in e.leads) and own(far(e, a)):
                    reach.setdefault((sd, far(e, a)), set()).add(a)
        shared = {k for k, lines in reach.items() if len(lines) > 1}
        self.joins: list[Join] = []
        self.feeds: dict[str, Line] = {}     # a left pin's net that a supply-row element feeds from below
        joins: dict[tuple[str, str], Join] = {}
        for (sd, _), ln in order:
            word = "stimulus" if sd == "L" else "load"
            uppermost = all(o.y >= ln.y for o in self.lines.values() if o.side == sd)
            above = max((o.y for o in self.lines.values() if o.side == sd and o.y < ln.y), default=None)
            st = ln.segs[0]
            while st:
                nxt = None
                for e in elems:
                    if e.name in zone or st.net not in (e.nets[p] for p in e.leads) or far(e, st.net) == st.net:
                        continue
                    near, end = pin_on(e, st.net), far(e, st.net)
                    zone[e.name] = word
                    if end == G:
                        st.cols.append(Col([(e, near)], G))
                    elif end in self.topnets and sd == "L" and st is ln.segs[0]:
                        self.sup.append(e)           # a bias source for a pin at the left: with the supplies
                        self.feeds[st.net], zone[e.name] = ln, "supply"
                    elif end in self.topnets and uppermost:
                        st.cols.append(Col([(e, near)], end, up=True))
                    elif not own(end):
                        st.cols.append(Col([(e, near)], end))
                    elif (sd, end) in shared:      # two lines reach this net: their columns are joined below
                        st.cols.append(Col([(e, near)], end))
                        if (sd, end) not in joins:
                            joins[(sd, end)] = Join(end, [])
                            self.joins.append(joins[(sd, end)])
                        joins[(sd, end)].cols.append(st.cols[-1])
                    else:       # a stack down to ground, or the line goes on
                        stack = self._stack(e, near, on, zone)
                        source = e.sym.attrs.get("type") in SOURCES
                        onward = all(d is e or (d.name in self._elem and (far(d, end) == G or own(far(d, end))))
                                     for d, _ in on[end])
                        lying = None
                        if not nxt and not source and onward:
                            self._lie(e, near)
                            lying = above is None or ln.y - above >= 10 - self._box(e)[1]
                        if stack and (source or not lying):
                            st.cols.append(Col(stack, G))
                            for d, _ in stack:
                                zone[d.name] = word
                        elif lying:
                            st.series, zone[e.name] = (e, near), "series"
                            nxt = Stretch(end)
                        else:
                            st.cols.append(Col([(e, near)], end))
                if nxt:
                    ln.segs.append(nxt)
                st = nxt
        for (sd, m), j in joins.items():      # the one element from a joined net to ground stands under it
            rest = [d for d, _ in on[m] if d.name not in zone]
            if len(rest) == 1 and rest[0].name in self._elem and far(rest[0], m) == G:
                j.dev, zone[rest[0].name] = rest[0], "stimulus" if sd == "L" else "load"
        for d in self.devs.values():
            if d is not dut and d.sym.pins and d.name not in zone:
                zone[d.name] = "aside"
        self.zone = zone

    def _stack(self, e: Dev, near: str, on: dict, zone: dict) -> list[tuple[Dev, str]] | None:
        """e and the elements under it, when they go down to ground one after another."""
        chain, n = [(e, near)], e.nets[_other(e, near)]
        while n != self.gnd:
            more = [(d, q) for d, q in on[n] if d is not chain[-1][0] and d.name in self._elem]
            if len(more) != 1 or more[0][0].name in zone or any(more[0][0] is c[0] for c in chain):
                return None
            d, q = more[0]
            chain.append((d, q))
            n = d.nets[_other(d, q)]
        return chain

    # ------------------------------------------------------------------ one drawing
    def _draw(self, forced: dict[str, str]) -> Sheet:
        self.by_label, self.remarks = dict(forced), []
        self._classify(forced)
        G, dut = self.gnd, self.devs[self._dut]
        dut.x = dut.y = 0.0
        dut.rot = dut.flip = 0
        pin_xy = {p.name: (p.x, p.y) for p in dut.sym.pins}
        g = dut.sym.graphics or (0, 0, 0, 0)
        xl, xr = min([g[0]] + [x for x, _ in pin_xy.values()]), max([g[2]] + [x for x, _ in pin_xy.values()])
        yt, yb = min([g[1]] + [y for _, y in pin_xy.values()]), max([g[3]] + [y for _, y in pin_xy.values()])

        # -- on the DUT's top and bottom pins. Where a neighbouring pin is within the name's width,
        #    the wire is longer and the name sits above the neighbour's label stub.
        self._name_wire = {p: NAME_WIRE + 40 * any(abs(x - pin_xy[p][0]) < _tw(dut.nets[p]) + 10
                                                   for x in self._beside(p, pin_xy))
                           for p in list(self.top) + list(self.under)}
        for p, e in self.top.items():
            self._stand(e, _other(e, next(q for q in e.leads if e.nets[q] == dut.nets[p])))
            e.x, e.y = pin_xy[p][0] - e.off(e.bot)[0], pin_xy[p][1] - self._name_wire[p] - e.off(e.bot)[1]
        for p, e in self.under.items():
            self._stand(e, next(q for q in e.leads if e.nets[q] == dut.nets[p]))
            e.x, e.y = pin_xy[p][0] - e.off(e.top)[0], pin_xy[p][1] + self._name_wire[p] - e.off(e.top)[1]
        # -- the lines, left then right, and what the loops need between them
        for lp in self.loops:
            for rung in lp.rungs:
                for e, a, _ in rung:
                    self._lie(e, _other(e, a))
                lp.need = max(lp.need, self._rung_len(rung) + (2 * TEE if rung else 0))
        bottoms: list[tuple[float, float]] = []      # (x, lowest y) of what stands under the lines
        tops: list[float] = [yt]
        out_l = self._place_lines("L", xl, bottoms, tops)
        out_r = self._place_lines("R", xr, bottoms, tops)
        # -- the supply row, from the DUT outward in the order of the tracks over the top (the
        #    nearest source feeds the lowest track), a bias source before a source to ground
        row_bot = yt - NAME_WIRE
        cur = out_l
        for e in self.sup:
            a, b = e.leads
            na, nb = e.nets[a], e.nets[b]
            self._stand(e, b if na == G or (nb in self.topnets and na not in self.topnets) else a)
        rank = lambda e: self.topnets.index(e.nets[e.top]) if e.nets[e.top] in self.topnets else len(self.topnets)
        for e in sorted(self.sup, key=lambda e: (rank(e), G in e.nets.values())):
            box = self._box(e)
            e.x = _grid(cur - box[2] - GAP, up=False)
            e.y = row_bot - e.off(e.bot)[1]
            cur = e.x + box[0]
        x_left = cur
        tops += [d.at(d.top)[1] for d in list(self.top.values()) + self.sup]
        # -- levels: tracks over the top, tracks and the loops' runs under the bottom
        top_terms, bot_terms = self._track_terms(dut)
        ytrk: dict[str, float] = {}
        y = _grid(min(tops), up=False) - JOIN
        for n in self.topnets:
            if len(top_terms.get(n, [])) > 1:
                ytrk[n] = y
                y -= JOIN
        y_top = y + JOIN
        low = [yb] + [pin_xy[p][1] + 20 for p in pin_xy if dut.nets[p] == G and self._side[p] == "B"]
        low += [e.at(e.bot)[1] + 20 for e in self.under.values()]
        y = _grid(max(low + [b for x, b in bottoms if x < xl]))
        for n in sorted(self.feeds, key=lambda n: self.feeds[n].feed) + self.botnets:      # leftmost first
            if len(bot_terms.get(n, [])) + (n in self.feeds) > 1:
                y += JOIN
                ytrk[n] = y
        # -- the bias row: under the stimulus, left of the loops, in the order of its pins
        cur = min([xl] + [x for ln in self.lines.values() if ln.side == "L"
                          for x in list(ln.tee.values()) + [ln.feed or xl]]) - 40
        for e in reversed(self.low):
            self._stand(e, next(p for p in e.leads if e.nets[p] != G))
            box = self._box(e)
            e.x = _grid(cur - box[2] - GAP, up=False)
            e.y = y + JOIN - e.off(e.top)[1]
            cur = e.x + box[0]
        x_left = min(x_left, cur)
        for lp in self.loops:
            a, b = lp.l.tee[id(lp)], lp.r.tee[id(lp)]
            y = max([y] + [bt for x, bt in bottoms if a < x < b])
            for rung in lp.rungs:
                boxes = [self._box(e) for e, _, _ in rung]
                y = _grid(y + JOIN + max([0] + [-bx[1] for bx in boxes]))
                lp.ys.append(y)
                self._place_rung(rung, a, b, y)
                y += max([0] + [bx[3] for bx in boxes])
        # -- what stands aside and what is only text, to the right
        cur = out_r + 60
        for d in self.devs.values():
            if self.zone.get(d.name) != "aside":
                continue
            if d.name in self._elem:
                self._stand(d, d.leads[0])
            box = self._box(d)
            names = max(_tw(n) for n in d.nets.values())
            pad = 10 + names if d.name in self._elem else 50 + names
            d.x, d.y = _grid(cur - box[0] + pad), 0.0
            cur = d.x + box[2] + (0 if d.name in self._elem else pad) + GAP
        ya = y_top
        for d in self.devs.values():
            if not d.sym.pins:
                box = self._box(d)
                d.x, d.y = _grid(cur + 40 - box[0]), _grid(ya - box[1])
                ya = d.y + box[3] + 40
        return self._emit(forced, pin_xy, ytrk, top_terms, bot_terms, x_left, y_top)

    def _rung_len(self, rung: list) -> float:
        n = [abs(e.off(a)[0] - e.off(b)[0]) for e, a, b in rung]
        gaps = [_grid(max(JOIN, _tw(e.nets[b]) + 20)) for e, _, b in rung[:-1]]
        return sum(n) + sum(gaps)

    def _place_rung(self, rung: list, x1: float, x2: float, y: float) -> None:
        """The rung's elements lying between the loop's two verticals, the left net's end first."""
        x = _grid((x1 + x2 - self._rung_len(rung)) / 2)
        for e, a, b in reversed(rung):       # b is the pin toward the left net
            e.x, e.y = x - e.off(b)[0], y - e.off(b)[1]
            x = e.at(a)[0] + _grid(max(JOIN, _tw(e.nets[a]) + 20))

    def _place_lines(self, sd: str, edge: float, bottoms: list, tops: list) -> float:
        """Columns of one side from the DUT outward, the lowest pin's first so that no line
        crosses another's drops. Returns how far the side reaches."""
        sgn = -1 if sd == "L" else 1
        lines = sorted((ln for ln in self.lines.values() if ln.side == sd), key=lambda ln: -ln.y)
        standing = [ln.y for ln in lines if any(not c.up for st in ln.segs for c in st.cols)]
        y_hang = max(standing) + DROP if standing else 0.0
        mine = [c for ln in lines for st in ln.segs for c in st.cols]
        joined = {}                  # the outermost column of each join -> the join
        for j in self.joins:
            if j.cols[0] in mine:
                j.cols.sort(key=mine.index)
                joined[j.cols[-1]] = j
        cur = edge
        for ln in lines:
            for lp in ln.loops:
                x = cur + sgn * TEE
                if sd == "R":
                    x = max(x, _grid(lp.l.tee[id(lp)] + lp.need))
                ln.tee[id(lp)] = cur = x
            if ln in self.feeds.values():
                ln.feed = cur = cur + sgn * TEE
            for st in ln.segs:
                for c in st.cols:
                    y = ln.y - DROP if c.up else y_hang
                    for d, near in c.devs:
                        self._stand(d, _other(d, near) if c.up else near)
                        d.y = y - d.off(near)[1]
                        y = d.y + d.off(d.bot)[1] + JOIN
                        box = self._box(d)
                        c.lo, c.hi = max(c.lo, -box[0]), max(c.hi, box[2])
                    names = [d.nets[_other(d, near)] for d, near in c.devs]
                    names = names[:-1] + ([c.end] if c.end != self.gnd else [])
                    if names:
                        c.lo = max(c.lo, 10 + max(_tw(n) for n in names))
                    inner, outer = (c.hi, c.lo) if sd == "L" else (c.lo, c.hi)
                    c.x = _grid(cur + sgn * max(40, inner + GAP), up=sd == "R")
                    for d, _ in c.devs:
                        d.x = c.x
                    cur = c.x + sgn * outer
                    last = c.devs[-1][0]
                    if c.up:
                        tops.append(last.y + last.off(last.top)[1] - 40)
                    else:
                        bottoms.append((c.x, last.y + last.off(last.bot)[1] + 20))
                    if c in joined:     # the join under it, clear of what stands between its columns,
                        j = joined[c]   # and the element to ground that stands there
                        xs = sorted(k.x for k in j.cols)
                        j.y = max(b for x, b in bottoms if xs[0] <= x <= xs[-1]) + 20
                        bottoms += [(k.x, j.y) for k in j.cols]
                        if j.dev:
                            self._stand(j.dev, next(p for p in j.dev.leads if j.dev.nets[p] == j.net))
                            j.dev.x, j.dev.y = c.x, j.y + 20 - j.dev.off(j.dev.top)[1]
                            box = self._box(j.dev)
                            cur = c.x + sgn * max(sgn * (cur - c.x), box[2] if sd == "R" else -box[0])
                            bottoms.append((c.x, j.dev.y + j.dev.off(j.dev.bot)[1] + 20))
                if st.series:
                    e, near = st.series
                    self._lie(e, near if sd == "R" else _other(e, near))
                    xn = _grid(cur + sgn * 40, up=sd == "R")
                    e.x, e.y = xn - e.off(near)[0], ln.y - e.off(near)[1]
                    cur = e.at(_other(e, near))[0]
        return cur

    def _track_terms(self, dut: Dev) -> tuple[dict, dict]:
        """Per net, the leads a track over the top (under the bottom) joins: (device, pin)."""
        top: dict[str, list] = {}
        bot: dict[str, list] = {}
        for e in list(self.top.values()) + self.sup:
            if e.nets[e.top] in self.topnets:
                top.setdefault(e.nets[e.top], []).append((e.name, e.top))
        for e in self.sup:
            if e.nets[e.bot] in self.botnets or e.nets[e.bot] in self.feeds:
                bot.setdefault(e.nets[e.bot], []).append((e.name, e.bot))
        for e in self.low:
            pin = next(p for p in e.leads if e.nets[p] != self.gnd)
            bot.setdefault(e.nets[pin], []).append((e.name, pin))
        for p, n in dut.nets.items():
            if self._side[p] == "T" and p not in self.top and n in self.topnets:
                top.setdefault(n, []).append((dut.name, p))
            elif self._side[p] == "B" and p not in self.under and n in self.botnets:
                bot.setdefault(n, []).append((dut.name, p))
        return top, bot

    # ------------------------------------------------------------------ writing the sheet
    def _emit(self, forced: dict, pin_xy: dict, ytrk: dict, top_terms: dict, bot_terms: dict,
              x_left: float, y_top: float) -> Sheet:
        G, dut = self.gnd, self.devs[self._dut]
        cv = Canvas()
        for d in self.devs.values():
            for p, n in d.nets.items():
                cv.points[d.at(p)] = n
        pre = Sheet(header="")
        for d in self.devs.values():
            pre.inst(d.symref, d.name, d.x, d.y, d.rot, d.flip, d.attrs)
        taken: list[geom.BBox] = []                  # bodies and texts: where no label may print
        for p in geom.placed_instances(schfile.parse(pre.dumps()), self.cache):
            if p.bbox():
                taken.append(p.bbox())
                if p.symbol.pins:
                    cv.boxes.append(p.bbox())
            taken += [b for _, b in p.text_boxes()]
        done: set[tuple[str, str]] = set()
        labels: list[tuple[float, float, str, int, bool]] = []
        grounds: list[tuple[float, float]] = []

        def name_now(net: str, x: float, y: float, flips: tuple, busy=()) -> None:
            """The name beside a short vertical wire, before the long wires are drawn: they keep
            off it, so a neighbouring pin whose wire would run through the text gets a label."""
            boxes = {f: _labbox(x, y, net, f, False) for f in flips}
            free = [f for f in flips if self._free(boxes[f], taken, cv)]
            clear = [f for f in free if not any(boxes[f][0] < bx < boxes[f][2] for bx in busy)]
            flip = (clear or free or list(flips))[0]
            labels.append((x, y, net, flip, False))
            taken.append(boxes[flip])
            cv.boxes.append(boxes[flip])

        def run(net: str, segs: list, terms: list) -> bool:
            segs = [s for s in segs if s[:2] != s[2:]]
            if net in forced or not cv.fits(net, segs):
                return False
            cv.commit(net, segs)
            done.update(terms)
            return True

        # a meter to its pin, a bias source to its pin: short wires that carry the net's name
        for p, e in list(self.top.items()) + list(self.under.items()):
            lead = e.bot if p in self.top else e.top
            (x, y), (_, y2) = pin_xy[p], e.at(lead)
            if run(dut.nets[p], [(x, y, x, y2)], [(dut.name, p), (e.name, lead)]):
                at = (y + y2) / 2 if self._name_wire[p] == NAME_WIRE else y2 + (20 if y2 < y else -20)
                name_now(dut.nets[p], x, _grid(at, step=10), (1, 0), self._beside(p, pin_xy))
        # lines
        for ln in self.lines.values():
            sgn = -1 if ln.side == "L" else 1
            x_in, terms = ln.x0, [(dut.name, ln.pin)]
            for i, st in enumerate(ln.segs):
                ends = [x_in] + [c.x for c in st.cols] + (list(ln.tee.values()) + [ln.feed or x_in] if i == 0 else [])
                if st.series:
                    ends.append(st.series[0].at(st.series[1])[0])
                    terms.append((st.series[0].name, st.series[1]))
                x_out = max(ends, key=lambda x: sgn * x)
                if x_out != x_in and run(st.net, [(x_in, ln.y, x_out, ln.y)], terms):
                    for c in st.cols:
                        d, near = c.devs[0]
                        run(st.net, [(c.x, ln.y, *d.at(near))], [(d.name, near)])
                for c in st.cols:       # inside a stack: the short wires between its elements
                    for (d1, n1), (d2, n2) in zip(c.devs, c.devs[1:]):
                        a, b = d1.at(_other(d1, n1)), d2.at(n2)
                        if run(d2.nets[n2], [(*a, *b)], [(d1.name, _other(d1, n1)), (d2.name, n2)]):
                            name_now(d2.nets[n2], a[0], _grid((a[1] + b[1]) / 2, step=10), (0, 1))
                if st.series:
                    e, near = st.series
                    x_in, terms = e.at(_other(e, near))[0], [(e.name, _other(e, near))]
        # joins: columns that end on one net, and the element that stands under them
        for j in self.joins:
            ends = [(d, _other(d, near)) for c in j.cols for d, near in c.devs[-1:]]
            xs = [d.at(p)[0] for d, p in ends]
            segs = [(min(xs), j.y, max(xs), j.y)] + [(*d.at(p), d.at(p)[0], j.y) for d, p in ends]
            if run(j.net, segs, [(d.name, p) for d, p in ends]) and j.dev:
                e = j.dev
                run(j.net, [(e.x, j.y, *e.at(e.top))], [(e.name, e.top)])
        # loops: down from the right pin's line, along the bottom, up to the left pin's
        for lp in self.loops:
            xa, xb = lp.l.tee[id(lp)], lp.r.tee[id(lp)]
            ya, yb_ = lp.l.y, lp.r.y
            for rung, y in zip(lp.rungs, lp.ys):
                left, right = lp.l.segs[0].net, lp.r.segs[0].net
                if not rung:
                    run(right, [(xb, yb_, xb, y), (xb, y, xa, y), (xa, y, xa, ya)], [])
                else:
                    first, last = rung[0], rung[-1]       # first is on the right net
                    run(right, [(xb, yb_, xb, y), (xb, y, first[0].at(first[1])[0], y)], [(first[0].name, first[1])])
                    run(left, [(xa, ya, xa, y), (xa, y, last[0].at(last[2])[0], y)], [(last[0].name, last[2])])
                    for (e1, _, b1), (e2, a2, _) in zip(rung, rung[1:]):
                        run(e1.nets[b1], [(e1.at(b1)[0], y, e2.at(a2)[0], y)], [(e1.name, b1), (e2.name, a2)])
                ya, yb_ = y, y                          # a second rung hangs from the first
        # tracks: over the top, under the bottom
        for terms in (top_terms, bot_terms):
            for n, ts in terms.items():
                if n not in ytrk:
                    continue
                y = ytrk[n]
                at = {t: self.devs[t[0]].at(t[1]) for t in ts}
                ok = [t for t in ts if n not in forced and cv.fits(n, [(*at[t], at[t][0], y)])]
                ups = [(*at[t], at[t][0], y) for t in ok]
                if n in self.feeds:                 # the wire comes up into the pin's line
                    ln = self.feeds[n]
                    ups.append((ln.feed, ln.y, ln.feed, y))
                xs = [u[0] for u in ups]
                if len(ups) > 1:
                    run(n, [(min(xs), y, max(xs), y)] + ups, ok)
        # every lead no wire reached: a ground symbol under it, or a label on a stub
        loose: dict[str, list[str]] = {}
        for d in self.devs.values():
            sides = self._sides(d) if d.block or d.name not in self._elem else {}
            for pin, n in d.nets.items():
                if (d.name, pin) in done:
                    continue
                x, y = d.at(pin)
                if sides:
                    dx, dy = {"L": (-1, 0), "R": (1, 0), "T": (0, -1), "B": (0, 1)}[sides[pin]]
                    length = 40
                elif d.rot in (1, 3):
                    dx, dy, length = (-1 if d.off(pin)[0] < 0 else 1), 0, 20
                else:
                    dx, dy, length = 0, (-1 if pin == d.top else 1), 20
                if n == G and (dx, dy) == (0, 1) and cv.fits(G, pts=[(x, y)]):
                    cv.commit(G, pts=[(x, y)])
                    grounds.append((x, y))
                    taken.append((x - 10, y, x + 25, y + 20))
                    cv.boxes.append((x - 10, y, x + 10, y + 20))
                    continue
                end = (x + dx * length, y + dy * length)
                seg = [(x, y, *end)]
                if not cv.fits(n, seg, [end]):
                    seg, end = [], (x, y)
                cv.commit(n, seg, [end])
                flips = (0, 1) if dx <= 0 else (1, 0)
                flip = next((f for f in flips if self._free(_labbox(*end, n, f, False), taken, cv)), flips[0])
                labels.append((*end, n, flip, False))
                taken.append(_labbox(*end, n, flip, False))
                loose.setdefault(n, []).append(f"{d.name}.{pin}")
        for n, where in loose.items():
            self.by_label[n] = (self.by_label[n] + ": " if n in self.by_label else "") + " ".join(where)
        if "aside" in self.zone.values():
            self.remarks.append("aside: no place of the template fits these; every lead has a label")
        # every wired net carries its name once (each separate piece of it, where a wire was refused)
        nets: dict[str, list] = {}
        for n, w in cv.wires:
            nets.setdefault(n, []).append(w)
        for n, segs in nets.items():
            for comp in _pieces(segs):
                if any(lab == n and any(connect.on_seg(x, y, s) for s in comp) for x, y, lab, _, _ in labels):
                    continue
                spot = self._spot(n, comp, cv, taken)
                labels.append((spot[0], spot[1], n, spot[2], spot[3]))
                taken.append(_labbox(spot[0], spot[1], n, spot[2], spot[3]))
        # the sheet, instances in the order described
        s = Sheet()
        top = min(y_top, min(b[1] for b in taken))
        right = max([v for _, w in cv.wires for v in (w[0], w[2])] + [lab[0] for lab in labels] + [g[0] for g in grounds]
                    + [d.at(p)[0] for d in self.devs.values() for p in d.nets])
        # above: the simulator's blocks stand where a note block beside the drawing would
        s.notes(self._notes, (x_left, top, right, max(b[3] for b in taken)), self._title,
                lift=85 if self._notes else 60, where="above")
        for d in self.devs.values():
            s.inst(d.symref, d.name, d.x, d.y, d.rot, d.flip, d.attrs)
        for x, y in grounds:
            s.gnd(x, y, G)
        for _, w in cv.wires:
            s.wire(*w)
        for x, y, n, flip, on_wire in labels:
            s.lab(x, y, n, flip=flip, wire=on_wire)
        for name, members, forced_props in self._groups:
            s.group(name, members, forced_props)
        return s

    @staticmethod
    def _free(box: geom.BBox, taken: list, cv: Canvas) -> bool:
        if any(geom.bbox_overlap(box, t) for t in taken):
            return False
        return not any(min(w[0], w[2]) < box[2] and max(w[0], w[2]) > box[0] and min(w[1], w[3]) < box[3]
                       and max(w[1], w[3]) > box[1] for _, w in cv.wires)

    def _spot(self, net: str, comp: list, cv: Canvas, taken: list) -> tuple:
        """Where a net's name goes: (x, y, flip, on a wire run). The longest free horizontal
        piece first, then a vertical one with the text beside it."""
        w = _tw(net)
        cands = []
        pieces = []
        for s in comp:
            if s[1] != s[3]:
                continue
            a, b = sorted((s[0], s[2]))
            cuts = {a, b}
            for _, v in cv.wires:
                if v[0] == v[2] and a < v[0] < b and min(v[1], v[3]) <= s[1] <= max(v[1], v[3]):
                    cuts.add(v[0])
            cuts |= {px for (px, py) in cv.points if py == s[1] and a < px < b}
            cuts = sorted(cuts)
            pieces += [(q - p, p, q, s[1]) for p, q in zip(cuts, cuts[1:]) if q - p >= w + 20]
        for _, p, q, y in sorted(pieces, reverse=True):
            cands.append((_grid((p + q + w) / 2, step=10), y, 0, True))
        for s in sorted((s for s in comp if s[0] == s[2]), key=lambda s: -abs(s[3] - s[1])):
            mid = _grid((s[1] + s[3]) / 2, step=10)
            cands += [(s[0], mid, 1, False), (s[0], mid, 0, False)]
        for c in cands:
            if self._free(_labbox(c[0], c[1], net, c[2], c[3]), taken, cv):
                return c
        return cands[0] if cands else (comp[0][0], comp[0][1], 1, False)


def _labbox(x: float, y: float, name: str, flip: int, on_wire: bool) -> geom.BBox:
    """What a label's text covers (estimate): on a wire run it ends at the point, above the wire."""
    w = _tw(name)
    if on_wire:
        return (x - w, y - 18, x, y - 1)
    return (x + 6, y - 9, x + 6 + w, y + 9) if flip else (x - 6 - w, y - 9, x - 6, y + 9)


def _pieces(segs: list) -> list[list]:
    """The wires of one net as the separate pieces they form."""
    out: list[list] = []
    for s in segs:
        joined = [c for c in out if any(connect.wires_join(s, o) for o in c)]
        for c in joined:
            out.remove(c)
        out.append([s] + [o for c in joined for o in c])
    return out
