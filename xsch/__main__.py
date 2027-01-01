"""Command line: xsch <command> ...   (bin/xsch of the kit; or python3 -m xsch from its root)

  init     --xschem-claude DIR [--pdk NAME] [--lib NAME=DIR ...]   write xsch.ini, xschemrc, library.defs here
  run      GEN.py [ARGS ...]                 run a generator script with the kit importable
  verify   SCH [--against OLD.spice] [--no-render] [--zoom x1 y1 x2 y2]   all the checks below, one report
  netlist  SCH [-o OUTDIR]                   headless netlist
  guard    OLD.spice NEW.spice               equivalence under a computed net mapping
  autonets DECK.spice [--subckts]            auto-named nets (netN) in a deck
  erc      SCH [--deck DECK.spice] [--external CELL]   connectivity per bit: width errors, and warnings for what floats
  overlaps SCH                               estimated collisions on a sheet
  style    SCH                               how it is drawn: pins not left along their lead, four-way junctions, texts past the right edge
  groups   SCH                               instance groups on a sheet, checked
  pins     SCH [--inst NAME]                 absolute pin coordinates of placed instances
  symbol   LIB/CELL [--raw]                  type, pins, box and template defaults of a symbol
  render   SCH [-o PNG] [--zoom x1 y1 x2 y2] [--size W H] [--display :N] [--annotate [RAW]]
                                             --annotate shows the operating point of RAW on the sheet
                                             (default <outdir>/<cell>.raw; the PNG is then <cell>_op.png)
  conventions [HEADING | --all]              the drawing rules: the section list, one section, or all

Settings come from xsch.ini in the working directory or a parent (`xsch init` writes one): the
xschem binary, the rc file, the library registry files, the output directory, and the cells
whose body the simulation supplies (external). Options override it: --xschem BIN, --rcfile RC,
--defs FILE (repeatable), --lib ROOT (repeatable), -o, --external CELL (repeatable).

Exit codes: 0 in order. 1 something was found: guard DIFFERENT, auto-named nets, an erc error,
overlap candidates, a style finding, a group problem, a netlist log with IS MISSING or SKIPPING,
verify FAIL (overlap candidates alone do not fail verify: they are for the render to judge; an
erc warning, something left floating, is printed and fails neither erc nor verify; a style
finding is a warning in verify). 2 no verdict: a symbol was not found, so its instances were
not checked (erc, overlaps, style, groups, verify), or `symbol` did not find the symbol.
"""
from __future__ import annotations

import argparse
import os
import runpy
import sys

from . import check, config, erc, geom, groups, netlist, place, render, schfile, verify

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="xsch", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    libs_opt = argparse.ArgumentParser(add_help=False)
    libs_opt.add_argument("--lib", action="append", default=[]); libs_opt.add_argument("--defs", action="append", default=[])
    run_opt = argparse.ArgumentParser(add_help=False)
    run_opt.add_argument("--rcfile"); run_opt.add_argument("--xschem")

    p = sub.add_parser("init"); p.add_argument("--xschem-claude", required=True); p.add_argument("--pdk", default="sky130A")
    p.add_argument("--lib", action="append", default=[], metavar="NAME=DIR"); p.add_argument("--dir", default=".")

    p = sub.add_parser("run"); p.add_argument("script"); p.add_argument("args", nargs=argparse.REMAINDER)

    p = sub.add_parser("verify", parents=[libs_opt, run_opt]); p.add_argument("sch"); p.add_argument("-o", "--outdir")
    p.add_argument("--against"); p.add_argument("--no-render", action="store_true")
    p.add_argument("--zoom", nargs=4, type=float); p.add_argument("--display")
    p.add_argument("--size", nargs=2, type=int, default=(2560, 1400)); p.add_argument("--external", action="append")

    p = sub.add_parser("netlist", parents=[run_opt]); p.add_argument("sch"); p.add_argument("-o", "--outdir")

    p = sub.add_parser("guard"); p.add_argument("old"); p.add_argument("new")

    p = sub.add_parser("autonets"); p.add_argument("deck"); p.add_argument("--subckts", action="store_true")

    for name in ("overlaps", "style", "pins", "groups", "erc"):
        p = sub.add_parser(name, parents=[libs_opt]); p.add_argument("sch")
        if name == "pins":
            p.add_argument("--inst")
        if name == "erc":
            p.add_argument("--deck"); p.add_argument("--external", action="append")

    p = sub.add_parser("symbol", parents=[libs_opt]); p.add_argument("symref"); p.add_argument("--raw", action="store_true")

    p = sub.add_parser("render", parents=[run_opt]); p.add_argument("sch"); p.add_argument("-o", "--png")
    p.add_argument("--zoom", nargs=4, type=float)
    p.add_argument("--display"); p.add_argument("--size", nargs=2, type=int, default=(2560, 1400))
    p.add_argument("--annotate", nargs="?", const="", metavar="RAW")

    p = sub.add_parser("conventions"); p.add_argument("heading", nargs="?"); p.add_argument("--all", action="store_true")

    a = ap.parse_args(argv)

    if a.cmd == "init":
        pairs = [tuple(x.split("=", 1)) if "=" in x else (os.path.basename(x.rstrip("/")), x) for x in a.lib]
        for path, what in config.init_project(a.dir, a.xschem_claude, a.pdk, pairs):
            print(f"{what:8s}{path}")
        return 0
    if a.cmd == "run":
        sys.path.insert(0, os.path.dirname(os.path.abspath(a.script)))
        sys.argv = [a.script] + a.args
        try:
            runpy.run_path(a.script, run_name="__main__")
        except place.PlaceError as e:       # the description's fault, said in one line
            print(f"cannot place: {e}", file=sys.stderr)
            return 1
        return 0
    if a.cmd == "conventions":
        return _conventions(a.heading, a.all)

    cfg = config.load()
    xschem = getattr(a, "xschem", None) or os.environ.get("XSCHEM") or cfg.xschem
    rcfile = getattr(a, "rcfile", None) or cfg.rcfile
    libs = [os.path.abspath(x) for x in getattr(a, "lib", [])] or _env_libs() or cfg.libs
    lib_map = config.read_defs([os.path.abspath(x) for x in getattr(a, "defs", [])] or cfg.defs)
    cache = geom.SymbolCache(libs, lib_map)
    external = getattr(a, "external", None) or cfg.external

    if a.cmd == "verify":
        lines, rc = verify.verify(a.sch, a.outdir or cfg.outdir, cache, rcfile, xschem, a.against, not a.no_render,
                                  tuple(a.zoom) if a.zoom else None, tuple(a.size), a.display, external)
        print("\n".join(lines))
        return rc
    elif a.cmd == "netlist":
        deck = netlist.netlist(a.sch, a.outdir or cfg.outdir, rcfile, xschem)
        print(deck)
        bad = netlist.log_problems(os.path.splitext(deck)[0] + ".netlist.log")
        if bad:
            print("the log reports symbols or instances left out:", *bad[:10], sep="\n  ")
            return 1
    elif a.cmd == "guard":
        rep = netlist.compare(netlist.read_deck(a.old), netlist.read_deck(a.new))
        print(rep.text())
        return 0 if rep.equivalent else 1
    elif a.cmd == "autonets":
        found = check.auto_named_nets(netlist.read_deck(a.deck), a.subckts)
        if not found:
            print("no auto-named nets")
            return 0
        for where, nets in found.items():
            print(f"{where}: {' '.join(nets)}")
        return 1
    elif a.cmd == "overlaps":
        pairs = check.overlaps(schfile.load(a.sch), cache)
        if pairs or not cache.missing:
            print(check.overlap_report(pairs))
        if cache.missing:     # their instances were left out: no verdict, whatever else was found
            print("INCOMPLETE: instances of these symbols were not checked (add --lib or --defs):", " ".join(sorted(cache.missing)))
            return 2
        return 1 if pairs else 0
    elif a.cmd == "style":
        found = check.style(schfile.load(a.sch), cache)
        if found or not cache.missing:
            print(check.style_report(found))
        if cache.missing:     # their pins were left out: no verdict, whatever else was found
            print("INCOMPLETE: instances of these symbols were not checked (add --lib or --defs):", " ".join(sorted(cache.missing)))
            return 2
        return 1 if found else 0
    elif a.cmd == "erc":
        found = erc.check(a.sch, cache, netlist.read_deck(a.deck) if a.deck else None, external)
        print("\n".join(erc.lines(found)) if found else "no findings")
        if cache.missing:     # their pins were left out, so a net may look open that is not
            print("INCOMPLETE: instances of these symbols were not read (add --lib or --defs):", " ".join(sorted(cache.missing)))
            return 2
        return 1 if erc.errors(found) else 0       # warnings are printed and do not fail
    elif a.cmd == "groups":
        found, loose = groups.check_groups(schfile.load(a.sch), cache)
        print(groups.report(found, loose))
        if cache.missing:     # device test and template defaults were not available for these
            print("INCOMPLETE: groups of these symbols were only partly checked (add --lib or --defs):", " ".join(sorted(cache.missing)))
            return 2
        return 1 if loose or any(g.problems for g in found.values()) else 0
    elif a.cmd == "pins":
        for pl in geom.placed_instances(schfile.load(a.sch), cache):
            if a.inst and pl.name != a.inst:
                continue
            x, y = pl.rec.xy
            print(f"{pl.name or '?'} {pl.rec.symref} at ({x:g},{y:g}) rot {pl.rec.rot} flip {pl.rec.flip}")
            for n, (px, py) in pl.pins().items():
                print(f"    {n:10s} ({px:g},{py:g})")
        if cache.missing:
            print("symbols not found (add --lib or --defs):", " ".join(sorted(cache.missing)))
    elif a.cmd == "symbol":
        path = a.symref if os.path.isfile(a.symref) else geom.resolve_symbol(a.symref, libs, lib_map)
        if not path:
            print("symbol not found", file=sys.stderr); return 2
        s = geom.load_symbol(path)
        if a.raw:
            print(path); print("K:", s.attrs); print("graphics bbox:", s.graphics)
            for pin in s.pins:
                print(f"    {pin.name:10s} {pin.dir:6s} ({pin.x:g},{pin.y:g})")
            return 0
        print(f"{a.symref}  type {s.attrs.get('type', 'none')}  {path}")
        print("pins: " + "  ".join(f"{q.name} {q.dir} ({q.x:g},{q.y:g})" for q in s.pins))
        if s.graphics:
            print("box: ({:g},{:g})..({:g},{:g})".format(*s.graphics))
        # defaults: a calculated one (an expression) is shown by name only
        print("template: " + " ".join(f"{k}={v}" if len(v) <= 24 else f"{k}=<expr>" for k, v in s.template.items()))
    elif a.cmd == "render":
        cell = os.path.splitext(os.path.basename(a.sch))[0]
        raw = None if a.annotate is None else (a.annotate or os.path.join(cfg.outdir, cell + ".raw"))
        png = a.png or os.path.join(cfg.outdir, cell + ("_op.png" if raw else ".png"))    # the plain render is kept
        print(render.render(a.sch, png, rcfile, xschem, tuple(a.size), tuple(a.zoom) if a.zoom else None, a.display,
                            annotate=raw))
    return 0


def _conventions(heading: str | None, everything: bool) -> int:
    """CONVENTIONS.md by section, so a session reads the part it needs."""
    path = os.path.join(KIT, "CONVENTIONS.md")
    if not os.path.isfile(path):
        print(f"CONVENTIONS.md is not beside the package ({KIT}); read it in the kit's repository", file=sys.stderr)
        return 2
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if everything:
        print(text, end="")
        return 0
    sections: list[tuple[str, list[str]]] = [("(introduction)", [])]
    for line in text.splitlines():
        if line.startswith("## "):
            sections.append((line[3:].strip(), []))
        sections[-1][1].append(line)
    if not heading:
        print("sections of CONVENTIONS.md (xsch conventions <part of a heading>; --all for everything):")
        for name, body in sections:
            print(f"  {len(body):4d} lines  {name}")
        return 0
    hits = [body for name, body in sections if heading.lower() in name.lower()]
    if not hits:
        print(f"no section matches {heading!r}", file=sys.stderr)
        return 2
    print("\n\n".join("\n".join(b).rstrip() for b in hits))
    return 0


def _env_libs() -> list[str]:
    v = os.environ.get("XSCH_LIBS") or os.environ.get("XSCHEM_LIBRARY_PATH") or ""
    return [p for p in v.replace(";", ":").split(":") if p]


if __name__ == "__main__":
    sys.exit(main())
