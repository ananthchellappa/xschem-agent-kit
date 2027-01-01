# xschem-agent-kit

Tools and conventions for drawing [xschem](https://xschem.sourceforge.io/) schematics from code
(by an AI agent or a script) that human designers accept: rails and rows, mirrors that read as
mirrors, every net named, the leg currents on the sheet, and a proof that the drawing is the
circuit.

The kit has three parts:

| part | what it is |
|---|---|
| `CONVENTIONS.md` | the drawing rules, with before/after renders, and the done-checklist |
| `xsch/` | a Python package (standard library only): place and wire a cell from its netlist and a one-line floorplan, draw a testbench from its netlist, write `.sch`/`.sym` files, read symbol geometry, netlist headless, prove equivalence, find auto-named nets, estimate collisions, declare and check instance groups, render to PNG |
| `skills/` | four [Agent Skills](https://agentskills.io) (`xschem-draw-cell`, `xschem-draw-bench`, `xschem-verify`, `xschem-groups`) that tell an agent how to use the two above; `.claude-plugin/plugin.json` installs them as a Claude Code plugin |

`examples/miller_ota` is a two-stage op-amp described in fifteen lines and drawn by the placer.
`examples/tb_miller_ota` is its testbench, described as its netlist and drawn by the bench template.
`examples/dabg_gm1` is a cell drawn by coordinates: generator, the written `.sch`/`.sym`, the
render, and the guard's verdict against an earlier hand-placed version of the same circuit.

## Why

A generator that drops devices on a grid and labels every pin produces a correct netlist and a
picture nobody can read. The rules here come from redrawing such sheets for a designer and
iterating with them over some twenty cells and benches. The checks come from the slips that
recurred: a wire landing one grid off a pin (a silent short), a bench whose DUT supply node was
`net1` in every plot, text printed over a wire, and a redraw that changed the simulator's answer
at the fourth digit because the instance order moved.

The kit's stance is **generate readable, verify by equivalence**: draw wired schematics the way a
designer would, then prove with a netlist comparison that the drawing is the circuit.

## Install

Linux or another Unix (native Windows is not supported), Python 3.10 or newer as `python3`,
[xschem-claude](https://github.com/ananthchellappa/xschem-claude), and for renders `xvfb-run` (Xvfb).

As a Claude Code plugin, so that the skills load on demand and `xsch` is on Claude's PATH:

```
/plugin install xschem-agent-kit --marketplace ananthchellappa/xschem-agent-kit
```

From a clone, for one session: `claude --plugin-dir <clone>`. Without Claude Code, `bin/xsch` of
a clone is the same command line (put `bin/` on PATH, or `pip install <clone>`), and other
agents read `skills/*/SKILL.md` directly.

Then once in each project, the directory that holds your schematic libraries:

```
xsch init --xschem-claude <xschem-claude checkout> --pdk sky130A --lib mylib=lib/mylib
```

It writes `xsch.ini` (the kit's settings: xschem binary, rc file, library registry, output
directory), `xschemrc` (registers the PDK workarea's libraries and yours with xschem-claude and
names the workarea's model directories, so a bench's netlist runs in the simulator) and
`library.defs` (your libraries), and leaves a file that exists alone. After that no command
needs a path to xschem, an rc or a library.

## Use

Ask Claude for a cell, a redraw or a bench; the skills drive these commands:

```
xsch run gen_cell.py                                   # run a generator script; the kit is importable
xsch verify lib/mylib/cell.sch                         # netlist, auto-named nets, connectivity, collisions, style, groups, render
xsch verify lib/mylib/cell.sch --against before.spice  # a redraw: also EQUIVALENT / DIFFERENT, with net renames
xsch symbol sky130_fd_pr/nfet3_g5v0d10v5               # type, pins, box and template defaults of a symbol
xsch pins   lib/mylib/cell.sch --inst M1               # absolute pin coordinates
xsch conventions [heading]                             # the drawing rules, one section at a time
```

`verify` prints one line per step and ends with `PASS`, `FAIL: <steps>` or `INCOMPLETE`; the
single steps are commands too (`netlist`, `guard`, `autonets`, `erc`, `overlaps`, `style`, `groups`, `render`;
`xsch --help`). The tools are built to keep an agent's token use low: one call instead of six,
short reports, no paths to repeat, and the rules readable a section at a time. The kit never
writes to a library it did not create.

A generator describes the cell and lets the placer draw it (`examples/miller_ota` is a whole
cell; the render is `examples/miller_ota/miller_ota.png`):

```python
from xsch.place import Cell
from xsch.pdk import sky130

c = Cell("ota5", sky130)
c.ports(inp="INP INN IB", out="OUT")
c.devices("""
    MP1 p d1   d1  VDD  W=2 L=1
    MP2 p OUT  d1  VDD  W=2 L=1
    M1  n d1   INP tail W=4 L=1 mult=2
    M2  n OUT  INN tail W=4 L=1 mult=2
    MN1 n tail IB  VSS  W=2 L=2 mult=2
    MN0 n IB   IB  VSS  W=2 L=2
""")                                             # the netlist, in netlist order
c.columns("MN0 | MP1 M1 | MN1 | MP2 M2")         # the floorplan: columns left to right
c.currents(MP1="5 uA", MP2="5 uA", MN1="10 uA (tail)", MN0="5 uA")   # only where a current flows at rest; never a zero
print(c.write("lib/mylib"))
```

The placer finds the rows, turns the pair's gates outward and the load mirror's toward each
other on one gate bus, draws every net as one trunk between two rows (a diode's short as the L
it is), puts bias nets on label stubs when told to, and lays a compensation network or an
offset source left out of the columns on the line it belongs to. It then reads its own drawing
back, wires and labels, and compares it with the description; a net that fails is redrawn with
labels and the report says which and why. Where no column plan fits (a sheet built around
sub-cell blocks) the same package writes a sheet by coordinates:
`examples/dabg_gm1/gen_dabg_gm1.py`.

A testbench is described as its netlist, and the bench template draws it around the DUT
(`examples/tb_miller_ota`; the render is `examples/tb_miller_ota/tb_miller_ota.png`):

```python
from xsch.bench import Bench
from xsch.pdk import sky130

b = Bench("tb_ota", sky130)
b.dut("x1", "mylib/ota", INN="OUT", VDD="VDD_DUT", VSS="0")   # PIN=net; other pins: the net of their own name
b.devices("""
    VSUP  V VDD 0        value={vsup}
    VDUT  V VDD VDD_DUT  value=0 savecurrent=true              # 0 V meter: the DUT's own current
    IB    I VDD IB       value={ib}
    VIN   V INP 0        value="pulse({vcm} {vcm+vstep} 1u 1n 1n 1 2)"
    CL    C OUT 0        value={cl}
""")
b.params(vsup=5, vcm=2.5, vstep=0.1, ib="5u", cl="2p")
b.corner("tt")
b.code("SIM", ".control\nsave all\nop\nwrite tb_ota.raw\nprint v(out) i(vdut)\n.endc")
print(b.write("lib/mylib"))
```

Where an element goes follows from what it connects, with the side of each DUT pin read from
its symbol: the supplies in a row at the left under one supply wire, a meter on the supply pin
it is in series with, bias sources under their pins or in a row below, the stimulus under the
input lines, the load at the right, and whatever joins an output to an input as a loop around
the bottom. Ground is a ground symbol under each lead; every other net is wired and named once.
The same self-check applies: a terminal no wire reaches gets a label, and the report says which.

The simulator runs beside the deck, `cd xsch_out && ngspice -b tb_ota.spice`, so `write
tb_ota.raw` leaves the operating point there. `xsch render lib/mylib/tb_ota.sch --annotate`
then prints the sheet with it (`xsch_out/tb_ota_op.png`): the DUT's current at the meter, the
current of every other source beside it.

## Drawing style

`xsch style` (a step of `xsch verify`, where its findings are warnings) reports what no netlist
shows and a reader sees at once:

- a pin whose wire does not continue its lead: a top pin is reached from above, a bottom pin
  from below, a left or right pin from its side, and the wire turns afterwards (`s.vh`, `s.hv`).
  Which way a lead points is read from the symbol's drawing;
- four wires meeting in one point. A crossing without a dot is not a connection and a
  connection is a T, so two branches join a trunk at different heights; the placer draws them
  20 units apart;
- a text over the drawing that ends to the right of its rightmost pin. `s.notes(notes, box,
  title)` and the placer's `title()` and `note()` wrap title and notes there, growing upwards,
  or put them beside a narrow drawing, whichever shows the drawing larger on a 16:9 screen.

A leg shows a current only when it carries a static one: `Sheet.leg` centres it on the leg and
refuses a zero, `currents(MP3=None)` tells the placer that a leg carries none, and
`Cell(..., static=False)` that a whole cell does (logic, a switch, a level shifter).

Text widths are an estimate from the advance widths of DejaVu Sans, the font xschem-claude
draws with on most Linux systems: within 0.2 % of what it draws when zoomed in, and within
about 3 % at the zoom of a whole sheet.

## Connectivity and buses

`xsch erc` (a step of `xsch verify`) counts connections per bit, on the sheet and on the
sub-cells under it, and reports two classes of finding.

- **Errors** fail the sheet: a pin whose width is not its net's (a bus pin on a rail is written
  `5*VSS`; N bussed instances take W x N bits or W shared); a no-connect of another width than
  its net; a bus tap of bits its bus does not have; two elements with one name once bussed
  instances are expanded; a sub-cell that netlists with an empty body, unless `xsch.ini` names
  it as `external` (a Verilog-A model the simulation supplies).
- **Warnings** are printed and the sheet passes: a bit with one connection (an output that
  drives nothing, an input that is not driven), and a bus tap that connects nothing. A
  no-connect as wide as its net ends the warning for a bit that is open on purpose.

```
erc       ok    1 warning(s)
            warning: xadc D[7:5]: outputs that drive nothing (net T[7:5])
...
PASS with 1 warning(s): now look at xsch_out/tb.png
```
`xsch erc` alone exits 1 on an error and 0 otherwise; each line starts with `error:` or
`warning:`. A net that a behavioural source's expression reads (`v(INP)`) or that a symbol
takes from an attribute (`body=VDD`) counts as connected. The sheet is read by the kit; where
xschem's netlist counts a named net differently, the netlist wins.

The writer draws buses: `s.bus((0, 0), (190, 0), lab="T[7:0]")`, `s.tap(190, 0, "[4:0]")` (it
returns where both ends landed), `s.noconn(x, y, 3)`, and a bussed instance is a name,
`s.inst("devices/res", "R[88:0]", ...)`. `s.inst` returns the placed pins, so a wire starts at
`p["D"]` and not at a coordinate worked out by hand.

## How the guard judges

xschem's SPICE netlister walks instances in file order and names unlabelled nets `netN` in
discovery order. A redraw therefore renames local nets while device lines keep their place, and
reordering devices moves ngspice's transient results at about the 1e-4 level. So the guard
compares element lines **in order**, under a net-name mapping it computes and checks to be
one-to-one, and compares subcircuit port lists literally. `examples/dabg_gm1/guard_output.txt`
shows a redraw that named four previously auto-named nets: EQUIVALENT, four renames.

## Instance groups

A group says that some devices are one matched device, split: the unit devices of a mirror, the
two halves of a pair. It is stored on its members as `xgroups=<group>:<prop>,<prop>`, the
properties that must stay identical. The premium build of xschem enforces groups (an edit that
changes `L` on one mirror device alone is refused); xschem-claude keeps the attribute and
netlists exactly as without it, so a sheet can always carry its groups.

```python
s.group("mirror_bias", ["MN1", "MN2", "MN3"], "W L nf")   # mult stays free: it sets the ratio
s.group("pair_in", ["M1", "M2"], "W L nf mult")
```

`Sheet.group` refuses members that do not already agree, and `xsch groups` checks a file's
groups without xschem. `skills/xschem-groups` says which devices to group, what to force
for each kind, and when to ask the designer instead.

## Layouts

The kit writes a library flat by default: `<lib>/<cell>.sch` and `<lib>/<cell>.sym`.
xschem-claude's own libraries are nested (`<lib>/<cell>/schematic/<cell>.sch`,
`<lib>/<cell>/symbol/<cell>.sym`), and its library registry reads both.
`cell_paths(lib, cell, layout=...)` writes either; `resolve_symbol` reads both.

## Status

Version 0.1: placer (columns of two-lead devices and transistors on two rails, sky130 kinds),
bench template (one DUT, two-lead elements around it), writer, geometry, netlist runner, guard,
auto-net check, connectivity check with buses, overlap estimate, instance groups, render, four
skills, three examples. Not yet: a bus pin or a bussed instance in the placer or the bench
template (by coordinates only);
in a cell, wiring to a sub-cell's pins (they get labels); in a bench, an element in series in
the supply other than the meter and an element between two pins of one side (a label each);
other PDKs' device kinds. Planned beyond that: a collision checker with exact extents, more
examples. See `HANDOFF.md` and `DECISIONS.md`.

## Licence

Apache-2.0. The kit contains no xschem source; xschem itself is GPL-2.0.
