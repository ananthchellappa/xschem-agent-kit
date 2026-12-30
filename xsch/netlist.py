"""Run xschem headless, read a SPICE deck, and the equivalence guard.

The guard answers one question: did a redraw change only the picture? It compares two decks
element by element, in order, under a net-name mapping it computes and checks to be
one-to-one. Names matter because a wired redraw renames the local nets xschem auto-names
(net1, net2, ... are minted in discovery order), while device lines keep their place.
Order matters because ngspice's results move at the 1e-4 level when the element order
changes; the guard therefore never compares as sets.

Exit codes are not the verdict: xschem may exit 0 after a Tcl error. The runner checks that
the deck exists and is non-empty, and keeps the log.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field

AUTO_NET = re.compile(r"^net\d+(_\d+)?$")      # net7, and net7_3 for a bit of an unnamed bus


def find_xschem(explicit: str | None = None) -> str:
    """The xschem binary: the argument, else $XSCHEM, else the first xschem on PATH."""
    for cand in (explicit, os.environ.get("XSCHEM"), shutil.which("xschem")):
        if cand:
            return cand
    raise FileNotFoundError("no xschem binary: set xschem in xsch.ini (`xsch init` writes one), "
                            "pass --xschem, set XSCHEM, or put xschem on PATH")


def log_problems(log: str) -> list[str]:
    """Lines of a netlist log that say a symbol was not found or an instance was left out."""
    try:
        with open(log, encoding="utf-8", errors="replace") as f:
            return [ln.strip() for ln in f if "IS MISSING" in ln or "SKIPPING" in ln]
    except OSError:
        return []


def netlist(sch: str, outdir: str, rcfile: str | None = None, xschem: str | None = None,
            timeout: float = 180, env: dict[str, str] | None = None) -> str:
    """Netlist a schematic headless into outdir/<cell>.spice; returns the deck path.

    Runs with a throwaway HOME (xschem writes ~/.xschem) and no inherited DISPLAY.
    """
    sch = os.path.abspath(sch)
    outdir = os.path.abspath(outdir)
    os.makedirs(outdir, exist_ok=True)
    cell = os.path.splitext(os.path.basename(sch))[0]
    deck = os.path.join(outdir, cell + ".spice")
    if os.path.exists(deck):
        os.remove(deck)
    cmd = [find_xschem(xschem), "-n", "-q", "--no_x", "-o", outdir]
    if rcfile:
        cmd += ["--rcfile", os.path.abspath(rcfile)]
    cmd.append(sch)
    with tempfile.TemporaryDirectory(prefix="xsch_home_") as home:
        e = dict(os.environ)
        e.pop("DISPLAY", None)
        e["HOME"] = home
        e.update(env or {})
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=e, cwd=outdir)
        except subprocess.TimeoutExpired as ex:
            raise RuntimeError(f"xschem netlist timed out after {timeout}s: {' '.join(cmd)}") from ex
    log = os.path.join(outdir, cell + ".netlist.log")
    with open(log, "w") as f:
        f.write(f"$ {' '.join(cmd)}\nrc={p.returncode}\n--- stdout ---\n{p.stdout}\n--- stderr ---\n{p.stderr}\n")
    if not os.path.isfile(deck) or os.path.getsize(deck) == 0:
        raise RuntimeError(f"xschem wrote no deck for {sch} (rc={p.returncode}); see {log}")
    return deck


# ------------------------------------------------------------------------------ decks
@dataclass
class Element:
    line: str
    name: str
    kind: str          # first letter, upper case
    nets: list[str]
    model: str         # subckt / model name, or the value of a passive / source
    params: list[str]  # key=value tokens in order


@dataclass
class Subckt:
    name: str
    ports: list[str]
    elements: list[Element] = field(default_factory=list)
    directives: list[str] = field(default_factory=list)
    noconn: list[str] = field(default_factory=list)     # nets under a no-connect ("* noconn NET" comments)


@dataclass
class Deck:
    path: str
    top: list[Element] = field(default_factory=list)
    directives: list[str] = field(default_factory=list)
    subckts: list[Subckt] = field(default_factory=list)
    noconn: list[str] = field(default_factory=list)

    def subckt(self, name: str) -> Subckt | None:
        for s in self.subckts:
            if s.name.lower() == name.lower():
                return s
        return None


def _join_continuations(text: str) -> list[str]:
    out: list[str] = []
    for raw in text.splitlines():
        ln = raw.rstrip()
        if not ln:
            continue
        if ln.startswith("+") and out:
            out[-1] += " " + ln[1:].strip()
        else:
            out.append(ln)
    return out


def parse_element(line: str) -> Element:
    toks = line.split()
    name = toks[0]
    kind = name[0].upper()
    params = [t for t in toks[1:] if "=" in t and not t.startswith(("{", "'"))]
    rest = [t for t in toks[1:] if t not in params]
    if kind in "XMQJZ":            # nets then a model / subckt name
        nets, model = (rest[:-1], rest[-1]) if rest else ([], "")
    elif kind == "D":
        nets, model = rest[:2], " ".join(rest[2:])
    elif kind in "EG":              # controlled sources: 4 nets, then the gain or expression
        nets, model = rest[:4], " ".join(rest[4:])
    else:                           # R C L V I F H B K and anything else: 2 nets, then the value
        nets, model = rest[:2], " ".join(rest[2:])
    return Element(line, name, kind, nets, model, params)


def read_deck(path: str) -> Deck:
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = _join_continuations(f.read())
    deck = Deck(path)
    cur: Subckt | None = None
    control = False
    for ln in lines:
        if ln.startswith("*"):
            if ln.startswith("* noconn "):          # xschem-claude's no-connect symbol writes its net
                (cur.noconn if cur else deck.noconn).append(ln.split()[2])
            continue
        low = ln.lower()
        if control or low.startswith(".control"):      # a bench's simulator commands: text, not elements
            control = not low.startswith(".endc")
            (cur.directives if cur else deck.directives).append(ln)
            continue
        if low.startswith(".subckt"):
            toks = ln.split()
            ports = [t for t in toks[2:] if "=" not in t]
            cur = Subckt(toks[1], ports)
            deck.subckts.append(cur)
            continue
        if low.startswith(".ends"):
            cur = None
            continue
        target_el = cur.elements if cur else deck.top
        target_dir = cur.directives if cur else deck.directives
        if ln.startswith("."):
            target_dir.append(ln)
        else:
            target_el.append(parse_element(ln))
    return deck


def auto_nets(elements: list[Element], noconn: list[str] = ()) -> list[str]:
    """Auto-named nets (netN, and netN_K on an unnamed bus) among the element connections, in
    order of first appearance. A net under a no-connect is left out: it is open on purpose and
    needs no name."""
    waived = {n.lstrip("#") for n in noconn}
    seen: list[str] = []
    for e in elements:
        for n in e.nets:
            if AUTO_NET.match(n) and n not in seen and n not in waived and n.rsplit("_", 1)[0] not in waived:
                seen.append(n)
    return seen


# ------------------------------------------------------------------------------ guard
@dataclass
class Report:
    equivalent: bool
    mapping: dict[str, str]
    problems: list[str]
    compared: int

    def text(self) -> str:
        head = "EQUIVALENT" if self.equivalent else "DIFFERENT"
        out = [f"{head}: {self.compared} element lines compared"]
        renamed = {a: b for a, b in self.mapping.items() if a != b}
        if renamed:
            out.append("net renames (old -> new): " + ", ".join(f"{a}->{b}" for a, b in sorted(renamed.items())))
        out += self.problems
        return "\n".join(out)


def compare_elements(old: list[Element], new: list[Element], where: str, mapping: dict[str, str],
                     reverse: dict[str, str], problems: list[str], params_in_order: bool = True) -> int:
    n = min(len(old), len(new))
    if len(old) != len(new):
        problems.append(f"{where}: {len(old)} element lines before, {len(new)} after")
    for i in range(n):
        a, b = old[i], new[i]
        tag = f"{where} line {i + 1} ({a.name})"
        if a.name.lower() != b.name.lower():
            problems.append(f"{tag}: element {a.name} became {b.name} (order or name changed)")
            continue
        if a.model.lower() != b.model.lower():
            problems.append(f"{tag}: model/value {a.model!r} became {b.model!r}")
        pa, pb = (a.params, b.params) if params_in_order else (sorted(a.params), sorted(b.params))
        if [p.lower() for p in pa] != [p.lower() for p in pb]:
            problems.append(f"{tag}: parameters {a.params} became {b.params}")
        if len(a.nets) != len(b.nets):
            problems.append(f"{tag}: {len(a.nets)} connections became {len(b.nets)}")
            continue
        for x, y in zip(a.nets, b.nets):
            xl, yl = x.lower(), y.lower()
            if xl in mapping and mapping[xl] != yl:
                problems.append(f"{tag}: net {x} maps to {mapping[xl]} elsewhere but to {y} here")
            elif yl in reverse and reverse[yl] != xl:
                problems.append(f"{tag}: net {y} is already the image of {reverse[yl]}, now also of {x}")
            else:
                mapping[xl], reverse[yl] = yl, xl
    return n


def compare(old: Deck, new: Deck) -> Report:
    """Element-by-element, in order, under a computed one-to-one net mapping; subcircuits by name
    with their port lists compared literally and their bodies under their own mapping."""
    problems: list[str] = []
    mapping: dict[str, str] = {}
    reverse: dict[str, str] = {}
    compared = compare_elements(old.top, new.top, "top", mapping, reverse, problems)
    old_names = [s.name.lower() for s in old.subckts]
    new_names = [s.name.lower() for s in new.subckts]
    if old_names != new_names:
        problems.append(f"subcircuits {old_names} became {new_names}")
    for s in old.subckts:
        t = new.subckt(s.name)
        if t is None:
            continue
        if [p.lower() for p in s.ports] != [p.lower() for p in t.ports]:
            problems.append(f".subckt {s.name}: ports {s.ports} became {t.ports}")
        m2: dict[str, str] = {}
        r2: dict[str, str] = {}
        compared += compare_elements(s.elements, t.elements, f".subckt {s.name}", m2, r2, problems)
        for k, v in m2.items():       # both sides carry the subcircuit's name, so an unchanged net is not a rename
            mapping[f"{s.name}.{k}"] = f"{s.name}.{v}"
    return Report(not problems, mapping, problems, compared)
