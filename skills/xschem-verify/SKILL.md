---
name: xschem-verify
description: Verify an xschem schematic in one call - netlist, auto-named nets, floating pins and bus widths, equivalence with an earlier version (a redraw changed only the picture), text and wire collisions, drawing style, instance groups, and a rendered PNG. Use after any edit to a .sch file, before committing a schematic, or when asked whether two schematics are the same circuit.
---

# Verify an xschem schematic

```
xsch verify cell.sch [--against before.spice] [--zoom x1 y1 x2 y2] [--no-render]
```
```
netlist   ok    xsch_out/cell.spice, 25 device lines
autonets  ok
erc       ok
guard     ok    EQUIVALENT: 25 element lines compared
            net renames (old -> new): net1->b1, net2->e1
overlaps  2 to judge on the render
          wire [...] with itext [...] near (0,-700)
style     ok
groups    ok    8 group(s)
render    ok    xsch_out/cell.png
PASS: now look at xsch_out/cell.png
```
Exit 0 `PASS`; 1 `FAIL: <steps>`, with the reason under each failed step; 2 `INCOMPLETE`, a
symbol the kit did not find, so erc, overlaps, style and groups were only partly checked. Then
look at the PNG: the render is the judge of the overlap candidates and of the drawing.

`PASS with 2 warning(s)`: the lines are under `erc` (something floats, each led by `warning:`)
or under `style` (how it is drawn). Fix the ones that are mistakes, and tell the user the ones
that remain, word for word. On a sheet you drew, every `style` line is a mistake.

`xsch` is the kit's command line; the plugin puts it on PATH (`${CLAUDE_PLUGIN_ROOT}/bin/xsch`;
from a clone, `bin/xsch`). The xschem binary, rc file, libraries and output directory come from
`xsch.ini` in the project (`xsch init --xschem-claude <checkout> [--pdk sky130A]` writes it).

## Single steps

| step | command | in order when |
|---|---|---|
| netlist | `xsch netlist cell.sch [-o DIR]` | prints the deck path; exit 1 if the log has `IS MISSING` or `SKIPPING` |
| auto-named nets | `xsch autonets deck.spice [--subckts]` | `no auto-named nets` |
| connectivity | `xsch erc cell.sch [--deck deck.spice]` | `no findings`, or only `warning:` lines (exit 0); an `error:` line exits 1 |
| equivalence | `xsch guard before.spice after.spice` | `EQUIVALENT`, with the net renames listed |
| collisions | `xsch overlaps cell.sch` | candidates listed; judge them on the render |
| drawing style | `xsch style cell.sch` | `no style findings`; else exit 1 (warnings in `verify`) |
| instance groups | `xsch groups cell.sch` | every group `ok`, or `no groups` (see the `xschem-groups` skill) |
| render | `xsch render cell.sch [-o PNG] [--zoom x1 y1 x2 y2] [--annotate]` | a PNG you then look at; `--annotate` shows the operating point of `xsch_out/cell.raw` |
| geometry | `xsch symbol LIB/CELL`, `xsch pins cell.sch [--inst NAME]` | pin coordinates for wiring |

`--against` needs the deck of the version before the change: `xsch netlist old.sch -o old`
before editing, or from the previous commit.

## What erc reports

Connections are counted per bit, on the sheet and on the sub-cells under it (their lines start
with the cell's name). Each line names the instance and pin.

`error:` lines fail the sheet:

- `5 bits on the 1-bit net LO`, `1 bit x 2 instances on the 4-bit net A[3:0]`: the net on a pin
  has the pin's width. A bus pin on a rail takes `5*LO`; N bussed instances take W x N bits, or
  W bits shared.
- `a 1-bit no-connect on the 3-bit net T[7:5]; name it l3[2:0]`: do that.
- `selects A[9:8], which the bus A[7:0] does not have`: correct the tap's slice.
- `RB[2] and RB2 are one name once the brackets are dropped`: rename one.
- `adc: an empty body in the netlist`: a symbol with no schematic; the simulation would run
  without the block. If its body is a Verilog-A file or a model the simulation supplies, name
  the cell in the project's `xsch.ini` (`external = adc`).

`warning:` lines are something left floating; the sheet passes and the user is told:

- `outputs that drive nothing`, `an input that is not driven`, `the only connection of net X`,
  `a pin of the cell that nothing in it is connected to`: a bit with one connection. If it is a
  mistake, connect it or fix the misspelt name. Only a bit that is open on purpose gets a
  no-connect as wide as its net (`s.noconn(x, y, 3)`), which ends the warning; do not place
  one to quiet a warning you have not understood.
- `its bus end is on an unnamed net`, `its bus end is on nothing`, `its tapped end is on
  nothing`, `its tapped net A[2:1] connects nothing`: the tap connects nothing. Its bus end sits
  on the named bus, the slice leaves its other end.
- `... in the netlist (not seen on the sheet)`: xschem's netlist has an open net that the kit's
  reading of the sheet missed; look at that net.

A tap is a connector, not a connection; a net under a no-connect needs no name; a net that an
expression reads (`v(INP)` in a behavioural source) or a symbol takes from an attribute
(`body=VDD`) is connected.

## What style reports

How the sheet is drawn, which no netlist shows. Each line says what to do:

- `MN5.D at (180,-190) is on the top of the device and its wire arrives from the left: leave
  the pin upwards, then turn`: a wire leaves a pin the way its lead points, on every side (a
  gate on the left is left to the left). Replace the wire by `s.vh(x, y, trunk_x, join_y)` for
  a top or bottom pin, `s.hv(x, y, lane_x, join_y)` for a side pin.
- `four wires meet at (20,-190), which reads as a crossing`: join one of the two branches
  higher or lower on the trunk.
- `text "..." ends at x = 2380, 940 past the drawing's right edge (1440): wrap it there`: no
  text over the drawing passes its rightmost pin. Write title and notes with
  `s.notes(notes, box, title)`, or with the placer's `title()` and `note()`: they wrap there,
  or stand beside a narrow drawing, which is not reported.

Pin leads are read from the symbol's drawing; text widths are estimates good to a few
percent, so a text is reported only when it passes the edge by more than that.

## How the guard judges

Element lines are compared **in order** (the netlister walks the `C` records in file order and
ngspice's results depend on that order at the 1e-4 level), under a net-name mapping the guard
computes and checks to be one-to-one. Device names, model or value, and parameters must match;
subcircuit port lists are compared literally and their bodies under their own mapping. A wired
redraw of a label-style sheet is EQUIVALENT with the auto-named nets mapped to their new names;
a wire landing on the wrong pin is DIFFERENT with the offending line named.

The ngspice result comparison is the stronger, optional check: re-run the nominal simulation and
compare the recorded numbers.

## Hygiene the kit applies

Every xschem run gets a throwaway HOME (xschem writes `~/.xschem`), no inherited DISPLAY (the
render starts its own Xvfb), and a timeout. The exit code of xschem is not the verdict: the deck
or PNG must exist.
