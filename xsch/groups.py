"""Instance groups on a sheet: read them and check them.

A group is two or more instances of one device symbol on one sheet whose chosen properties
must stay identical (the unit device of a mirror, the two halves of a pair). It is stored on
its members, as xgroups=<group>:<prop>,<prop> in each member's attributes (schfile has the
grammar; Sheet.group writes it). The premium build of xschem enforces groups; xschem-claude
keeps the attribute and netlists as if it were not there.

The premium build checks a group when its own commands make one, and does not check one it
reads from a file. A file written by a generator, or edited where groups are not enforced, is
therefore checked here:

  read_groups(recs)            the groups a sheet carries, and the entries that are in no group
  check_groups(recs, cache)    the same groups with their problems filled in
  report(groups, loose)        the text `xsch groups` prints
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from . import geom, schfile

# symbol types that are not devices: pins and labels, probes, code and annotation symbols.
# Device types are too many to list (every PDK names its own), so everything else passes.
NOT_DEVICE = frozenset(
    "ipin opin iopin label show_label bus_tap noconn probe scope annotator netlist_commands "
    "netlist_options logo launcher timescale architecture arch_declarations verilog_preprocessor "
    "attributes port_attributes use package stop".split())


@dataclass
class Group:
    name: str
    members: list[str] = field(default_factory=list)            # instance names, in file order
    symrefs: dict[str, str] = field(default_factory=dict)       # member -> symbol reference
    forced: dict[str, list[str]] = field(default_factory=dict)  # member -> the list it carries
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    _recs: dict[str, schfile.Rec] = field(default_factory=dict, repr=False)

    @property
    def props(self) -> list[str]:
        """The forced properties: the union of the members' lists, in the order first written."""
        out: list[str] = []
        for m in self.members:
            out += [q for q in self.forced[m] if q not in out]
        return out


def read_groups(recs: list[schfile.Rec]) -> tuple[dict[str, Group], list[str]]:
    """(groups by name, in the order first met; entries that are in no group, one sentence each)."""
    groups: dict[str, Group] = {}
    loose: list[str] = []
    for r in schfile.instances(recs):
        found = [m.group(2) for m in schfile._ATTR.finditer(r.fields[-1]) if m.group(1) == "xgroups"]
        if not found:
            continue
        inst = r.name or "?"
        if len(found) > 1:
            loose.append(f"{inst} has {len(found)} xgroups attributes; xschem reads the first, "
                         "the entries of the others are in no group")
        value = found[0]
        if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
            value = value[1:-1]
        for name, props in schfile.parse_xgroups(schfile.unescape(value)):
            if not schfile.GROUP_NAME.match(name):
                loose.append(f"{inst}: {name!r} is not a group name, so this entry is in no group")
                continue
            g = groups.setdefault(name, Group(name))
            if inst in g.members:
                loose.append(f"{inst} names group {name} twice")
                continue
            g.members.append(inst)
            g.symrefs[inst] = r.symref
            g.forced[inst] = props
            g._recs[inst] = r
    return groups, loose


def _schematic_of(sym_path: str) -> str | None:
    """The schematic that belongs to a symbol file, in either library layout, if it exists."""
    d, base = os.path.split(sym_path)
    cell = os.path.splitext(base)[0]
    for c in (os.path.join(d, cell + ".sch"), os.path.join(os.path.dirname(d), "schematic", cell + ".sch")):
        if os.path.isfile(c):
            return c
    return None


def _symbol_problem(symref: str, sym: geom.Symbol) -> str | None:
    t = sym.attrs.get("type", "")
    if not t or t in NOT_DEVICE:
        return f"{symref} is not a device (type {t or 'none'})"
    if t == "subcircuit" and _schematic_of(sym.path):
        return f"{symref} is a subcircuit with its own schematic; group the devices inside it"
    if any("@prop_ptr" in v for k, v in sym.attrs.items() if "format" in k):
        return f"{symref} prints its whole attribute text into the netlist, xgroups included"
    return None


def check_groups(recs: list[schfile.Rec], cache: geom.SymbolCache | None = None) -> tuple[dict[str, Group], list[str]]:
    """read_groups, with each group's problems filled in.

    With a SymbolCache the symbol is read too: whether it is a device, and its template, whose
    default is a member's value where the member does not carry the property. A symbol that is
    not found ends up in cache.missing, and the checks that needed it were not made.
    """
    groups, loose = read_groups(recs)
    for g in groups.values():
        if "." in g.name:
            g.notes.append("a '.' in a group name collides with block paths in the layout export")
        if len(g.members) < 2:
            g.problems.append(f"one member ({g.members[0]}): the group enforces nothing")
            continue
        first = g.members[0]
        same = [m for m in g.members if g.symrefs[m] == g.symrefs[first]]
        for m in g.members:
            if m not in same:
                g.problems.append(f"{m} is {g.symrefs[m]}, {first} is {g.symrefs[first]}: a group has one symbol")
        if len({tuple(g.forced[m]) for m in g.members}) > 1:
            g.problems.append("members force different properties: "
                              + "; ".join(f"{m} {','.join(g.forced[m]) or 'none'}" for m in g.members))
        for q in g.props:
            if q in schfile.GROUP_OWN_KEYS:
                g.problems.append(f"{q} is xschem's own attribute and cannot be forced")
        sym = cache.get(g.symrefs[first]) if cache is not None else None
        template: dict[str, str] = {}
        if sym is not None:
            p = _symbol_problem(g.symrefs[first], sym)
            if p:
                g.problems.append(p)
            template = sym.template
        for q in g.props:
            if q in schfile.GROUP_OWN_KEYS:
                continue
            values = {}
            for m in same:
                a = g._recs[m].attrs
                if q in a:
                    values[m] = schfile.unescape(a[q])
                elif q in template:
                    values[m] = template[q]
            if not values:
                if sym is not None:
                    g.problems.append(f"{q}: neither the symbol's template nor any member has it")
            elif len(values) < len(same):
                if sym is not None:      # the symbol is known and has no default for it
                    lack = " ".join(m for m in same if m not in values)
                    g.problems.append(f"{q}: {lack} has no value and the symbol's template has no default")
            if len(set(values.values())) > 1:
                g.problems.append(f"{q} differs: " + ", ".join(f"{m} {v}" for m, v in values.items()))
    return groups, loose


def report(groups: dict[str, Group], loose: list[str]) -> str:
    if not groups and not loose:
        return "no groups"
    lines = [f"{len(groups)} group(s)"]
    for g in groups.values():
        lines.append(f"  {g.name}: {' '.join(g.members)}; forces {' '.join(g.props) or 'nothing'}; "
                     f"{g.symrefs[g.members[0]]}; {'ok' if not g.problems else 'PROBLEM'}")
        lines += [f"      {p}" for p in g.problems]
        lines += [f"      note: {n}" for n in g.notes]
    lines += [f"  in no group: {s}" for s in loose]
    return "\n".join(lines)
