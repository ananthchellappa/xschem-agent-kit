---
name: xschem-verify
description: Verify an xschem schematic in one call - netlist, auto-named nets, equivalence with an earlier version (a redraw changed only the picture), text and wire collisions, instance groups, and a rendered PNG. Use after any edit to a .sch file, before committing a schematic, or when asked whether two schematics are the same circuit.
---

# Verify an xschem schematic

```
xsch verify cell.sch [--against before.spice] [--zoom x1 y1 x2 y2] [--no-render]
```
```
netlist   ok    xsch_out/cell.spice, 25 device lines
autonets  ok
guard     ok    EQUIVALENT: 25 element lines compared
            net renames (old -> new): net1->b1, net2->e1
overlaps  2 to judge on the render
          wire [...] with itext [...] near (0,-700)
groups    ok    8 group(s)
render    ok    xsch_out/cell.png
PASS: now look at xsch_out/cell.png
```
Exit 0 `PASS`; 1 `FAIL: <steps>`, with the reason under each failed step; 2 `INCOMPLETE`, a
symbol the kit did not find, so overlaps and groups were only partly checked. Then look at the
PNG: the render is the judge of the overlap candidates and of the drawing.

`xsch` is the kit's command line; the plugin puts it on PATH (`${CLAUDE_PLUGIN_ROOT}/bin/xsch`;
from a clone, `bin/xsch`). The xschem binary, rc file, libraries and output directory come from
`xsch.ini` in the project (`xsch init --xschem-claude <checkout> [--pdk sky130A]` writes it).

## Single steps

| step | command | in order when |
|---|---|---|
| netlist | `xsch netlist cell.sch [-o DIR]` | prints the deck path; exit 1 if the log has `IS MISSING` or `SKIPPING` |
| auto-named nets | `xsch autonets deck.spice [--subckts]` | `no auto-named nets` |
| equivalence | `xsch guard before.spice after.spice` | `EQUIVALENT`, with the net renames listed |
| collisions | `xsch overlaps cell.sch` | candidates listed; judge them on the render |
| instance groups | `xsch groups cell.sch` | every group `ok`, or `no groups` (see the `xschem-groups` skill) |
| render | `xsch render cell.sch [-o PNG] [--zoom x1 y1 x2 y2]` | a PNG you then look at |
| geometry | `xsch symbol LIB/CELL`, `xsch pins cell.sch [--inst NAME]` | pin coordinates for wiring |

`--against` needs the deck of the version before the change: `xsch netlist old.sch -o old`
before editing, or from the previous commit.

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
