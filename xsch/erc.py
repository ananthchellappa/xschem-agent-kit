"""Connectivity rules, counted per bit, on a sheet and on the sub-cells drawn under it.

Errors: the netlist is not what the drawing says, and `xsch verify` fails.

  width           a pin whose width is not its net's. A pin W bits wide on N bussed instances
                  takes a net of W x N bits, or of W bits shared by all; a bus pin on a rail is
                  written 5*VSS. Two labels of different widths on one net.
  no-connect      a no-connect of another width than its net.
  tap             a tap whose slice the bus does not have.
  names           two elements with one name once bussed instances are expanded; names that
                  differ only by brackets (RB[2] beside RB2) count as one.
  empty sub-cell  a subcircuit with an empty body in the deck (a symbol with no schematic),
                  unless the project names the cell as external (xsch.ini: its body is a
                  Verilog-A file or a model the simulation supplies).

Warnings: something floats. It is always reported, and the sheet still passes.

  open bit        a bit with exactly one connection: an output that drives nothing, an input that
                  is not driven, the only connection of its net, a pin of the cell that nothing
                  in it uses. Silenced only by a no-connect (devices/noconn) as wide as the net
                  it sits on.
  tap             a bus tap is a connector, not a connection: neither end counts. A tap whose bus
                  end is on nothing or on an unnamed net, whose tapped end is on nothing, or
                  whose tapped net connects nothing.

The sheet is read here, without xschem (xsch.connect's rules for wires, plus buses as
xsch.bus expands them: a pin bit of element k takes net bit (k*W + j) mod the net's width, which
is what xschem-claude netlists). A net that a symbol's format takes from an attribute (a FET's
body=VDD, a standard cell's VPWR) and a net that an expression reads (v(INP) in a behavioural
source's value) count as connections of that net, never as findings of their own.

With the deck xschem wrote, the deck's count wins for a named net: an open bit the deck shows
with two connections is dropped, and a net the deck shows with one connection that this reading
neither reported nor waived is reported from the deck. A floating bit cannot go unreported, and
a connection this reading cannot see cannot put a line in the report.
"""
from __future__ import annotations

import glob
import os
import re
from collections import Counter
from dataclasses import dataclass, field

from . import bus, connect, geom, netlist, schfile

PORT_TYPES = ("ipin", "opin", "iopin")
NOT_CONNECTIONS = frozenset({"probe", "scope", "show_label", "stop", "ic"})   # symbols with a pin that connect nothing
SURE_KINDS = frozenset("XMQJZDEGRCLVIBFH")  # element letters whose nets the deck reader splits off for certain
QUIET = ("attr", "read")                    # connections that count but are never reported on their own
_READ = re.compile(r"(?<![A-Za-z0-9_])v\(\s*([^\s(),]+)\s*(?:,\s*([^\s(),]+)\s*)?\)", re.I)


def reads(text: str) -> list[str]:
    """The nets an expression reads as v(NET) or v(NET1, NET2), in order, each once. A name
    with a dot (a node of another level), a brace or an @ (a parameter) is not a net of the sheet."""
    out: list[str] = []
    for m in _READ.finditer(text):
        for n in m.groups():
            if n and not re.search(r"[.@{}$\\'\"]", n) and n not in out:
                out.append(n)
    return out


class Finding(str):
    """One line of the report. A warning is something left floating: it is printed and the
    sheet passes. Anything else is an error."""
    warning: bool = False

    def __new__(cls, text: str, warning: bool = False):
        f = super().__new__(cls, text)
        f.warning = warning
        return f


def errors(found: list[Finding]) -> list[Finding]:
    return [f for f in found if not f.warning]


def count(found: list[Finding]) -> str:
    """'1 error(s), 2 warning(s)', either part left out when there is none of it."""
    e = len(errors(found))
    parts = ([f"{e} error(s)"] if e else []) + ([f"{len(found) - e} warning(s)"] if len(found) > e else [])
    return ", ".join(parts)


def lines(found: list[Finding]) -> list[str]:
    """The findings as the reports print them, each led by its class."""
    return [("warning: " if f.warning else "error: ") + f for f in found]


@dataclass
class Conn:
    inst: str      # the instance as written (R[4:0]); empty for a pin of the cell
    elem: str      # the element (R[3])
    pin: str       # the pin as written (D[7:0]), or the port's label
    bit: str       # the pin's bit (D[7])
    dir: str       # in | out | inout | port


@dataclass
class Open:
    """The bits of one pin that are the only connection of their nets."""
    inst: str
    pin: str
    way: str                               # in | out | inout | port
    rows: list[tuple[str, str, str]]       # element, pin bit, net bit ("" on an unnamed net)

    def text(self, connected: frozenset = frozenset()) -> str | None:
        rows = [r for r in self.rows if r[2] not in connected]
        if not rows:
            return None
        many = len(rows) > 1
        nets = [r[2] for r in rows if r[2]]
        net = f"net {bus.compress(nets)}" if nets else "an unnamed net"
        if self.way == "port":
            return (f"{bus.compress([r[1] for r in rows])}: {'pins' if many else 'a pin'} of the cell that nothing in it "
                    "is connected to")
        elems = list(dict.fromkeys(r[0] for r in rows))
        who = f"{self.inst} {bus.compress([r[1] for r in rows])}" if len(elems) == 1 and bus.width(self.inst) == 1 else \
            f"{bus.compress(elems)} {bus.compress(list(dict.fromkeys(r[1] for r in rows)))}"
        if self.way == "out":
            return f"{who}: {'outputs that drive' if many else 'an output that drives'} nothing ({net})"
        if self.way == "in":
            return f"{who}: {'inputs that are' if many else 'an input that is'} not driven ({net})"
        return f"{who}: the only connection of {net}"


@dataclass
class Level:
    items: list = field(default_factory=list)         # findings in order: a line (an error), a Finding, or an Open
    reported: set[str] = field(default_factory=set)   # named bits reported with one connection
    waived: set[str] = field(default_factory=set)     # named bits under a no-connect, right width or not
    ports: list[str] = field(default_factory=list)    # the bits of the cell's own pins
    globals: set[str] = field(default_factory=set)
    subcells: list[tuple[str, str]] = field(default_factory=list)   # (cell, symbol file) of the sub-cells placed
    missing: set[str] = field(default_factory=set)

    def text(self, connected: frozenset = frozenset()) -> list[Finding]:
        """The findings as lines; `connected` names the nets known to have more connections.
        An open bit is a warning, and so is a line added as one; a plain line is an error."""
        out = [Finding(x.text(connected) or "", True) if isinstance(x, Open) else
               x if isinstance(x, Finding) else Finding(x) for x in self.items]
        return [x for x in out if x]

    @property
    def findings(self) -> list[Finding]:
        return self.text()


def attr_nets(fmt: str) -> list[str]:
    """The attributes a symbol's netlist format reads a net from: `@body` in
    "@name @pinlist @body @model L=@L", `@VPWR` in a standard cell's. They are the bare @attribute
    tokens after the first pin and before the first key=value, the last token (the model) aside."""
    toks = fmt.replace("\\n", " ").split()
    first = next((i for i, t in enumerate(toks) if t == "@pinlist" or t.startswith("@@")), None)
    if first is None:
        return []
    span: list[str] = []
    for t in toks[first + 1:]:
        if "=" in t:
            break
        span.append(t)
    return [t[1:] for t in span[:-1] if re.fullmatch(r"@[A-Za-z_][A-Za-z0-9_]*", t)]


def _bits(n: int) -> str:
    return "1 bit" if n == 1 else f"{n} bits"


def read(recs: list[schfile.Rec], cache: geom.SymbolCache) -> Level:
    """The findings of one sheet."""
    lv = Level()
    sets = connect._Sets()
    segs = [tuple(r.coords) for r in recs if r.kind == "N"]
    for i, a in enumerate(segs):
        sets.find(("w", i))
        for j in range(i):
            if connect.wires_join(a, segs[j]):
                sets.join(("w", i), ("w", j))

    def point(xy):
        pt = ("p", round(xy[0], 3), round(xy[1], 3))
        if pt not in sets.up:
            sets.find(pt)
            for i, s in enumerate(segs):
                if connect.on_seg(xy[0], xy[1], s):
                    sets.join(pt, ("w", i))
        return pt

    labels: list[tuple[str, str, bool, tuple]] = []     # text, symbol type, global, point
    pins: list[tuple[geom.Placed, geom.Pin, tuple]] = []
    noconns: list[tuple[str, tuple]] = []
    taps: list[tuple[str, str, tuple | None, tuple | None]] = []
    elements: list[str] = []
    by_attr: list[tuple[str, str]] = []                 # (instance, net) connections a format takes from an attribute
    by_read: list[tuple[str, str]] = []                 # (instance, net) nets an attribute's expression reads
    for p in geom.placed_instances(recs, cache):
        if p.symbol is None:
            lv.missing.add(p.rec.symref)
            continue
        kind = p.symbol.attrs.get("type", "")
        at = {name: point(xy) for name, xy in p.pins().items()}
        if kind == "label" or kind in PORT_TYPES:
            lab = p.rec.attrs.get("lab", p.symbol.template.get("lab", ""))
            labels += [(lab, kind, "global" in p.symbol.attrs, pt) for pt in at.values()]
        elif kind == "noconn":
            noconns += [(p.name, pt) for pt in at.values()]
        elif kind == "bus_tap":
            taps.append((p.name, p.rec.attrs.get("lab", p.symbol.template.get("lab", "")), at.get("bus"), at.get("tap")))
        elif kind in NOT_CONNECTIONS or p.rec.attrs.get("spice_ignore", "false") not in ("false", "0", ""):
            continue
        elif at or kind == "subcircuit":
            pins += [(p, pin, at[pin.name]) for pin in p.symbol.pins]
            elements += bus.expand(p.name)
            for a in attr_nets(p.symbol.attrs.get("format", "")):
                net = p.rec.attrs.get(a, p.symbol.template.get(a, ""))
                if net:
                    by_attr.append((p.name, net))
            by_read += [(p.name, n) for v in p.rec.attrs.values() for n in reads(v)]
            if kind == "subcircuit":
                cell = os.path.splitext(os.path.basename(p.symbol.path))[0]
                if (cell, p.symbol.path) not in lv.subcells:
                    lv.subcells.append((cell, p.symbol.path))

    group = sets.find
    held: Counter = Counter(group(("w", i)) for i in range(len(segs)))    # what is drawn in a group, taps aside
    for _, _, _, pt in labels:
        held[group(pt)] += 1
    for _, _, pt in pins:
        held[group(pt)] += 1
    for _, pt in noconns:
        held[group(pt)] += 1

    # names: the labels on a group, then what the taps derive from them (a tap of a tap takes a round more)
    names: dict[object, list[str]] = {}
    for lab, _, _, pt in labels:
        if lab not in names.setdefault(group(pt), []):
            names[group(pt)].append(lab)
    tapped: dict[str, tuple[str, str]] = {}      # tap -> (bus label, tapped label)
    for _ in range(len(taps) + 1):
        more = False
        for name, lab, b, t in taps:
            if name in tapped or b is None or t is None or not names.get(group(b)):
                continue
            of = names[group(b)][0]
            got = bus.base(of) + lab if lab.startswith("[") or lab.isdigit() else lab
            tapped[name] = (of, got)
            if got not in names.setdefault(group(t), []):
                names[group(t)].append(got)
            more = True
        if not more:
            break

    # bits: a named group has the bits of its first label, and further labels of the same width
    # are the same bits; an unnamed group is as wide as the widest thing on it
    alias = connect._Sets()
    bits: dict[object, list] = {}
    for g, labs in names.items():
        first = bus.expand(labs[0])
        bits[g] = [("b", n) for n in first]
        for other in labs[1:]:
            ob = bus.expand(other)
            if len(ob) == len(first):
                for a, b in zip(first, ob):
                    alias.join(("b", a), ("b", b))
            else:
                lv.items.append(f"one net carries labels of different widths: {labs[0]} ({_bits(len(first))}) and "
                                f"{other} ({_bits(len(ob))})")
    wide: dict[object, int] = {}
    for p, pin, pt in pins:
        if group(pt) not in bits:
            wide[group(pt)] = max(wide.get(group(pt), 0), bus.width(p.name) * bus.width(pin.name))
    for name, pt in noconns:
        if group(pt) not in bits and group(pt) not in wide:
            wide[group(pt)] = bus.width(name)
    for g, w in wide.items():
        bits[g] = [("u", g, i) for i in range(w)]

    def netname(g) -> str:
        return names[g][0] if g in names else ""

    conns: dict[object, list[Conn]] = {}
    for p, pin, pt in pins:
        g = group(pt)
        elems, pbits, nb = bus.expand(p.name), bus.expand(pin.name), bits[g]
        n, w = len(elems), len(pbits)
        if not (len(nb) == n * w or (n > 1 and len(nb) == w)):
            what = _bits(w) + (f" x {n} instances" if n > 1 else "")
            if g in names:
                hint = f"; for one net on every bit write {w}*{names[g][0]}" if len(nb) == 1 else ""
                lv.items.append(f"{p.name} {pin.name}: {what} on the {len(nb)}-bit net {names[g][0]}{hint}")
            else:
                lv.items.append(f"{p.name} {pin.name}: {what} on an unnamed net {_bits(len(nb))} wide")
        for k in range(n):
            for j in range(w):
                root = alias.find(nb[(k * w + j) % len(nb)])
                conns.setdefault(root, []).append(Conn(p.name, elems[k], pin.name, pbits[j], pin.dir or "inout"))
    for inst, net in by_attr:
        for e in bus.expand(inst):
            for n in bus.expand(net):
                conns.setdefault(alias.find(("b", n)), []).append(Conn(inst, e, "", n, "attr"))
    known = {b[1].lower(): b[1] for bl in bits.values() for b in bl if b[0] == "b"}      # a simulator ignores case
    for inst, net in by_read:
        n = known.get(net.lower(), net)
        for e in bus.expand(inst):
            conns.setdefault(alias.find(("b", n)), []).append(Conn(inst, e, f"v({net})", n, "read"))
    is_global = {alias.find(("b", "0"))}
    for lab, kind, glob, pt in labels:
        for n in bus.expand(lab):
            root = alias.find(("b", n))
            if kind in PORT_TYPES:
                conns.setdefault(root, []).append(Conn("", "", lab, n, "port"))
                lv.ports.append(n)
            if glob:
                is_global.add(root)
                lv.globals.add(n)

    # no-connects: one as wide as its net waives every bit of it; another width is an error
    waived: set = set()
    for name, pt in noconns:
        g = group(pt)
        nb = bits[g]
        roots = {alias.find(b) for b in nb}
        waived |= roots
        lv.waived |= {b[1] for b in nb if b[0] == "b"}
        if bus.width(name) != len(nb):
            on = f"the {len(nb)}-bit net {netname(g)}" if g in names else f"an unnamed net {_bits(len(nb))} wide"
            fix = bus.base(name) + (f"[{len(nb) - 1}:0]" if len(nb) > 1 else "")
            lv.items.append(f"{name}: a {bus.width(name)}-bit no-connect on {on}; name it {fix}")

    # open bits (warnings): one connection, no no-connect, not a global net; one line per pin and kind
    name_of: dict[object, str] = {}
    for g, bl in bits.items():
        for b in bl:
            if b[0] == "b":
                name_of.setdefault(alias.find(b), b[1])
    opens: dict[tuple, Open] = {}
    for root, cl in conns.items():
        if len(cl) == 1 and cl[0].dir not in QUIET and root not in is_global and root not in waived:
            c = cl[0]
            opens.setdefault((c.inst, c.pin, c.dir), Open(c.inst, c.pin, c.dir, [])).rows.append((c.elem, c.bit, name_of.get(root, "")))
            if root in name_of:
                lv.reported.add(name_of[root])
    lv.items += opens.values()

    # taps: one that connects nothing is a warning, one that names bits the bus lacks an error
    for name, lab, b, t in taps:
        if b is None or t is None:
            continue
        if not held[group(b)]:
            lv.items.append(Finding(f"{name}: its bus end is on nothing", True))
        elif name not in tapped:
            lv.items.append(Finding(f"{name}: its bus end is on an unnamed net", True))
        elif lab.startswith("["):
            of, got = tapped[name]
            lack = [n for n in bus.expand(got) if n not in bus.expand(of)]
            if lack:
                lv.items.append(f"{name}: selects {bus.compress(lack)}, which the bus {of} does not have")
        if not held[group(t)]:
            lv.items.append(Finding(f"{name}: its tapped end is on nothing", True))
        elif name in tapped and not any(conns.get(alias.find(("b", n))) for n in bus.expand(tapped[name][1])):
            lv.items.append(Finding(f"{name}: its tapped net {tapped[name][1]} connects nothing", True))

    # element names after expansion
    seen: dict[str, str] = {}
    told: set[str] = set()
    for e in elements:
        key = re.sub(r"[\[\]]", "", e).lower()
        if key in seen and key not in told:
            told.add(key)
            lv.items.append(f"two elements are named {e}" if seen[key] == e else
                            f"{seen[key]} and {e} are one name once the brackets are dropped")
        seen.setdefault(key, e)
    return lv


def schematic_of(sym_path: str) -> str | None:
    """The schematic drawn for a symbol file: beside it (flat layout) or in the cell's schematic
    view (nested layout)."""
    d, f = os.path.split(sym_path)
    cell = os.path.splitext(f)[0]
    cands = [os.path.join(d, cell + ".sch")]
    if os.path.basename(d) == "symbol":
        cands.append(os.path.join(os.path.dirname(d), "schematic", cell + ".sch"))
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


def veriloga_of(sym_path: str) -> str | None:
    """A Verilog-A file for a symbol: beside it, or in a view folder of the cell (nested layout)."""
    d, f = os.path.split(sym_path)
    cell = os.path.splitext(f)[0]
    cands = [os.path.join(d, cell + ".va")]
    if os.path.basename(d) == "symbol":
        cands += sorted(glob.glob(os.path.join(os.path.dirname(d), "*", cell + ".va")))
    return next((c for c in cands if os.path.isfile(c)), None)


def check(sch: str, cache: geom.SymbolCache, deck: netlist.Deck | None = None, external: list[str] = ()) -> list[Finding]:
    """The findings of a sheet and of every sub-cell drawn under it, one line each, errors first;
    a sub-cell's are prefixed with its name. With the deck xschem wrote for the sheet, also the empty
    subcircuits (those named in `external` aside) and any one-connection net this reading missed. A sheet with a symbol that was
    not found gives no findings: its pins are unknown, so its nets would only look open."""
    levels: dict[str, Level] = {}

    def walk(path: str, name: str) -> None:
        lv = levels[name] = read(schfile.load(path), cache)
        for cell, sym in lv.subcells:
            below = schematic_of(sym)
            if below and cell not in levels:
                walk(below, cell)

    top = os.path.splitext(os.path.basename(sch))[0]
    walk(sch, top)
    counts: dict[str, Counter] = {}          # per level, the deck's connections of each net
    if deck is not None:
        for name, elements, ports in [(top, deck.top, [])] + [(s.name, s.elements, s.ports) for s in deck.subckts]:
            lv = levels.get(name)
            if lv is not None and not lv.missing and all(e.kind in SURE_KINDS for e in elements):
                counts[name] = Counter(n for e in elements for n in e.nets)
                counts[name].update(ports if ports else lv.ports)
                low = {k.lower(): k for k in counts[name]}
                for e in elements:              # a net an expression reads is connected there too
                    counts[name].update(low[r.lower()] for r in reads(e.line) if r.lower() in low)
    out: list[Finding] = []
    for name, lv in levels.items():
        if not lv.missing:
            more = frozenset(n for n, c in counts.get(name, {}).items() if c > 1)
            out += [Finding((f"{name}: " if name != top else "") + f, f.warning) for f in lv.text(more)]
    if deck is not None:
        syms = {cell.lower(): sym for lv in levels.values() for cell, sym in lv.subcells}
        accepted = {x.lower() for x in external}
        for s in deck.subckts:
            if s.elements or s.directives or s.name.lower() in accepted:
                continue
            if veriloga_of(syms.get(s.name.lower(), "")):
                out.append(Finding(f"{s.name}: an empty body in the netlist: no schematic, and its Verilog-A file is not in "
                                   "this deck (if the simulation supplies the body, name the cell under external in xsch.ini)"))
            else:
                out.append(Finding(f"{s.name}: an empty body in the netlist (a symbol with no schematic behind it)"))
        glob = {"0"} | {t.lower() for d in deck.directives if d.lower().startswith(".global") for t in d.split()[1:]}
        for name, elements in [(top, deck.top)] + [(s.name, s.elements) for s in deck.subckts]:
            lv = levels.get(name)
            first = {n: e.name for e in reversed(elements) for n in e.nets}
            for n, c in counts.get(name, {}).items():
                if c == 1 and n in first and not netlist.AUTO_NET.match(n) and n.lower() not in glob \
                        and n not in lv.globals and n not in lv.reported and n not in lv.waived:
                    out.append(Finding((f"{name}: " if name != top else "") +
                                       f"{first[n]}: the only connection of net {n} in the netlist (not seen on the sheet)", True))
    return sorted(out, key=lambda f: f.warning)       # errors first, each class in the order found

