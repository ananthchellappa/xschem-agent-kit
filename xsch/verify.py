"""Every check of a drawn sheet in one call, with a short report.

  netlist    xschem writes a deck, and its log has no IS MISSING and no SKIPPING
  autonets   no net is auto-named (netN), in the cell or in the sub-cells netlisted with it
  erc        connectivity per bit, here and in the sub-cells. Errors fail: pin and net widths,
             a no-connect of the wrong width, colliding element names, empty sub-cells.
             Warnings are shown and do not: open bits, a bus tap that connects nothing
  guard      with a reference deck: the same circuit under a one-to-one net renaming
  overlaps   estimated collisions; candidates to judge on the render, never a failure
  style      how the sheet is drawn: a pin whose wire does not continue its lead, four wires
             meeting in one point, a text past the drawing's right edge. Warnings, never a failure
  groups     the sheet's instance groups are in order
  render     a PNG to look at

The report is one line per step, details only where something was found, and a last line that
says PASS (with the number of warnings, if any), FAIL (which steps) or INCOMPLETE (symbols that
were not found).
"""
from __future__ import annotations

import os

from . import check, erc, geom, groups, netlist, render, schfile


def _short(path: str) -> str:
    rel = os.path.relpath(path)
    return path if rel.startswith("..") else rel


def verify(sch: str, outdir: str, cache: geom.SymbolCache, rcfile: str | None = None, xschem: str | None = None,
           against: str | None = None, do_render: bool = True, zoom: tuple | None = None,
           size: tuple[int, int] = (2560, 1400), display: str | None = None,
           external: list[str] = ()) -> tuple[list[str], int]:
    """(report lines, exit code: 0 pass, 1 a step failed, 2 no failure but symbols were missing)."""
    out: list[str] = []
    failed: list[str] = []
    cell = os.path.splitext(os.path.basename(sch))[0]

    def step(name: str, ok: bool, text: str, details: list[str] | None = None) -> None:
        out.append(f"{name:9s} {'ok  ' if ok else 'FAIL'}  {text}".rstrip())
        out.extend("            " + d for d in (details or []))
        if not ok:
            failed.append(name)

    deck = None
    try:
        path = netlist.netlist(sch, outdir, rcfile, xschem)
        bad = netlist.log_problems(os.path.join(outdir, cell + ".netlist.log"))
        deck = netlist.read_deck(path)
        n = len(deck.top) + sum(len(s.elements) for s in deck.subckts)
        step("netlist", not bad, f"{_short(path)}, {n} device lines" if not bad else "the log reports symbols or instances left out", bad[:6])
    except (RuntimeError, FileNotFoundError) as e:
        step("netlist", False, str(e).splitlines()[0])
    if deck is not None:
        auto = check.auto_named_nets(deck, include_subckts=True)
        step("autonets", not auto, "" if not auto else "auto-named nets: name them", [f"{k}: {' '.join(v)}" for k, v in auto.items()])
        if against:
            try:
                rep = netlist.compare(netlist.read_deck(against), deck)
                lines = rep.text().splitlines()
                step("guard", rep.equivalent, lines[0], lines[1:9])
            except OSError as e:
                step("guard", False, str(e))
    found = erc.check(sch, cache, deck, external)       # an error fails; what floats is a warning and is only shown
    warned = len(found) - len(erc.errors(found))
    step("erc", not erc.errors(found), erc.count(found), erc.lines(found)[:12])
    recs = schfile.load(sch)
    pairs = check.overlaps(recs, cache)
    if pairs:
        out.append(f"overlaps  {len(pairs)} to judge on the render")
        out.extend("          " + ln for ln in check.overlap_report(pairs).splitlines()[1:11])
    else:
        out.append("overlaps  none")
    drawn = check.style(recs, cache)                     # how it is drawn: shown and counted, never a failure
    warned += len(drawn)
    step("style", True, f"{len(drawn)} warning(s)" if drawn else "", drawn[:12])
    found, loose = groups.check_groups(recs, cache)
    problems = [f"{g.name}: {p}" for g in found.values() for p in g.problems] + loose
    if found or loose:
        step("groups", not problems, f"{len(found)} group(s)", problems[:10])
    else:
        out.append("groups    none")
    png = None
    if do_render:
        try:
            png = render.render(sch, os.path.join(outdir, cell + ".png"), rcfile, xschem, size, zoom, display)
            step("render", True, _short(png))
        except (RuntimeError, FileNotFoundError) as e:
            step("render", False, str(e).splitlines()[0])
    if cache.missing:
        out.append("INCOMPLETE: symbols not found, so erc, overlaps, style and groups were only partly checked: "
                   + " ".join(sorted(cache.missing)))
    if failed:
        out.append("FAIL: " + ", ".join(failed))
        return out, 1
    if cache.missing:
        return out, 2
    out.append("PASS" + (f" with {warned} warning(s)" if warned else "") + (f": now look at {_short(png)}" if png else ""))
    return out, 0
