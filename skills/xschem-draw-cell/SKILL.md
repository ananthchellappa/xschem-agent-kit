---
name: xschem-draw-cell
description: Draw or redraw an xschem schematic cell (.sch + .sym) with the xsch tools so that it reads like a textbook schematic and netlists exactly as intended. Use when asked to create, generate, redraw or clean up an analog cell for xschem (amplifier, mirror, bandgap, comparator, switch), or when a sheet looks like a SPICE import.
---

# Draw an xschem cell

`xsch` is the kit's command line. The plugin puts it on PATH (it is
`${CLAUDE_PLUGIN_ROOT}/bin/xsch`; from a clone of the kit, `bin/xsch`). It reads `xsch.ini` in
the project for the xschem binary, the rc file and the libraries, so commands carry no paths.
No `xsch.ini` yet: `xsch init --xschem-claude <xschem-claude checkout> [--pdk sky130A] [--lib NAME=DIR]`
writes it, with an rc and a library registry, once.

Read the drawing rules once per session: `xsch conventions --all` (`xsch conventions` lists the
sections, `xsch conventions <heading>` prints one).

## 1. Describe the cell; the placer draws it

Decide the picture first: which legs stand side by side, left to right (bias diode at the far
left, each sink under the stage it feeds, signal flowing left to right). That is the one line
of floorplan. Everything else is the netlist.

```python
from xsch.place import Cell
from xsch.pdk import sky130

c = Cell("ota5", sky130)                       # rails are VDD and VSS unless vdd=, vss= say otherwise
c.title("ota5: five-transistor OTA")
c.ports(inp="INP INN IB", out="OUT")
c.devices("""
    MP1 p d1   d1  VDD  W=2 L=1
    MP2 p OUT  d1  VDD  W=2 L=1
    M1  n d1   INP tail W=4 L=1 mult=2
    M2  n OUT  INN tail W=4 L=1 mult=2
    MN1 n tail IB  VSS  W=2 L=2 mult=2
    MN0 n IB   IB  VSS  W=2 L=2
""")                                           # NAME KIND nets key=value, in netlist order
c.columns("MN0 | MP1 M1 | MN1 | MP2 M2")       # left to right; within a column top to bottom
c.currents(MP1="5 uA", MP2="5 uA", MN1="10 uA (tail)", MN0="5 uA")
c.group("pair_in", "M1 M2", "W L nf mult")     # matched sets: the xschem-groups skill
print(c.write("lib/mylib"))                    # .sch, and the .sym if there is none
```
Run it with `xsch run gen_cell.py`. The report says what was wired, what goes by label and
why, and which legs have no current written.

- **A leg current only where one flows at rest.** `currents(MP3=None)` says a leg carries none
  and writes nothing; `Cell("shifter", sky130, static=False)` says it of the whole cell (logic, a
  switch, a driver, a level shifter). A zero is refused. A current in one state only says
  which: `"10 uA while Q is high"`.

- **Kinds** (sky130): `n p n18 p18 nvt` take `d g s [b]`, `npn` `c b e [sub]`, `pnp` `c b e`,
  `res` `p m [b]` (`model=res_generic_m1 W= L=` is a metal resistor, two leads), `cap` `c0 c1`;
  `V I R C` are the ideal elements (`value=`). A two-lead
  kind names its upper net first. Anything else: `c.dev(name, symref, {pin: net}, attrs)`; a
  sub-cell: `c.block(name, symref, {pin: net})`, which takes a column of its own.
- **Decided for you**: rows (p-type hang from VDD, the rest stand on VSS, each one row beyond
  the device its lead lands on); pair gates outward; a two-device mirror's gates facing on one
  bus with the diode's L; one trunk per net; a lone input's pin straight on its gate; leg
  currents on the rails; every pin left along its lead, no four wires in one point; title and
  notes over the drawing, wrapped at its rightmost pin, or beside a narrow one; instance order
  as written.
- **`~` in front of a column** mirrors it (gates to the right): the right half of a
  differential cell, `"A1 A2 | P1 | T | ~ P2 | ~ B1 B2"`.
- **Left out of `columns()`**: a source in series with one gate is drawn on that gate's line;
  a chain between two nets (Rz, Cc) lies on a line between them.
- **`c.bias("VBN VCP")`** draws bias and control nets as labels on 40-unit stubs (a diode on
  such a net keeps its drawn short, with the port on it). Use it for what the reader need not
  follow; a signal stays a wire.
- **`by label:` in the report** lists every other label with its reason (no channel two
  terminals reach, a block's pin, a trunk that would touch another net). Another column
  order can turn it back into a wire; a label left on a signal needs a reason you accept.
- A redraw: write the devices in the old cell's order with the old names; `c.write` keeps an
  existing `.sym`.
- **Nothing in a design cell to measure with**: no 0 V source, no ammeter. A current inside
  the cell is read from the bench (the draw-bench skill). A loop that stability analysis opens
  is broken with a PDK metal resistor (`RBRK res fb INN model=res_generic_m1 W=1 L=1`, in a
  column of its own: lying in a gate's line, its four lines of text run into what is above). A
  source that injects an offset is permitted. On a redraw keep what is there, since the
  netlist must stay equivalent, and tell the designer about a meter.

The placer checks its own drawing: wires and labels are read back and compared with the
description, and a net that fails is redrawn with labels. `xsch verify` is still the verdict.

## 2. What the placer does not draw

A cell built around sub-cell blocks, a layout no column plan gives (a testbench has its own
template: the `xschem-draw-bench` skill). Either add to the
placed sheet (`s = c.build()`, `c.xy("M1", "G")` gives a pin's place, then `s.wire`, `s.lab`,
`s.text`, `s.write(path)`), or write the sheet yourself:

```python
from xsch.schfile import Sheet, cell_paths, write_sym
from xsch.pdk import sky130 as pdk
s = Sheet()
s.pin("iopin", 0, -700, "VDD", flip=1); s.wire(0, -700, 1200, -700)
pdk.fet(s, "MP1", "p", 300, -640, 6, 6, "VDD")        # W=6 L=6, body VDD
s.wire(320, -670, 320, -700)                           # the lead to the rail, 30 units
s.lab(260, -640, "vbp"); s.leg(320, -700, "2 uA")     # a leg current only where one flows at rest; never a zero
s.vh(320, -610, 500, -560)                             # out of a top or bottom pin: along its lead to y, then across
s.hv(280, -640, 200, -500)                             # out of a side pin: along its lead to x, then up or down
s.notes(["Why MP1 is 6/6: ..."], (0, -700, 1200, 140), title="cell: what it is")   # box: the drawing's pins and wires
s.pin("ipin", 0, -300, "T[4:0]"); s.bus((0, -300), (400, -300))   # a multi-bit signal: one bus pin on a drawn bus
t = s.tap(200, -300, "[3]")                            # a tap: wire bit T[3] on from t["tap"]
r = s.inst("devices/res", "R[88:0]", 600, -100)        # a bussed instance (89 units); inst returns {pin: (x, y)}
s.bus(r["P"], (600, -200), lab="TAP[88:0]")            # a bus is its name: lab puts the label on it
s.noconn(600, -200, 89, rot=1)                         # open on purpose: one no-connect as wide as the net; rot 1 marks above
s.write(cell_paths("lib/mylib", "cell")[0])
```
Geometry comes from the symbols, never from memory: `s.inst` and the `pdk` helpers return
`{pin: (x, y)}` with rotation and flip applied; `xsch symbol LIB/CELL` (pins, box,
defaults), `xsch pins cell.sch --inst M1` (where they landed). `flip 1` mirrors x; a vertical
two-pin device with `rot 1` has its first pin at +x, with `rot 3` at -x. The rules the writer
cannot enforce are yours: rails as wires, bodies stubbed to the source, one visible diode tap
per mirror, pair gates outward, every net named, instances in the old order on a redraw. A
wire leaves a pin the way its lead points (top: up, bottom: down, a gate on the left: left):
`s.wire(*pin, trunk_x, pin_y)` from a top pin lands on it sideways, and so does a vertical wire
that ends on a gate. Use `s.vh` and `s.hv`, and give two branches onto one trunk different
heights (20 apart), so that no four wires meet in one point. `s.notes` takes the drawing's box
(x1, y1, x2, y2 of its pins and wires): it wraps the notes over the drawing at the rightmost
pin, or puts them beside a narrow drawing, whichever shows the drawing larger on a screen.

## 3. Verify, in one call

```
xsch verify lib/mylib/cell.sch                         # a new cell
xsch verify lib/mylib/cell.sch --against old/cell.spice    # a redraw: old/ holds `xsch netlist old.sch -o old`
```
One line per step (netlist, autonets, guard, erc, overlaps, style, groups, render) and a last
line: `PASS`, `FAIL: <steps>` or `INCOMPLETE` (a symbol the kit did not find: fix `defs` in
`xsch.ini`). `overlaps` lists candidates for the render to judge; they do not fail the run.
`style` warnings are drawing faults (a pin not left along its lead, four wires in one point, a
text past the rightmost pin): fix them, they are not for the user to live with.

Then look at the PNG it names, at the zoom a reader would use (`--zoom x1 y1 x2 y2` renders a
part). Fix collisions by moving devices, not by moving labels onto wires, and verify again.
Finish with the checklist: `xsch conventions "calling a drawing done"`.

## 4. Say why on the sheet

A reviewer reads sizes as closely as topology. For every item of *Notes a reviewer expects on
the sheet* (`xsch conventions reviewer`) that applies (a switch above minimum size, a mirror
device wider than 1.5 x W_min, a FET current ratio of 10 or more, a thermometer-coded trim, a
block scaled up for its load) add a note saying what the choice buys: `c.note("...")`.

## Traps
- A brace in an attribute value must be escaped in the file; `Sheet` does it. Hand-written
  `raw()` lines must carry `\{...\}` themselves. A value with spaces cannot go in a
  `devices()` line: use `c.dev`.
- A port and a differently named label on one wire: xschem keeps the port name and floats the
  other silently. One name per net.
- A `dc` value on a source is ignored in transient when a `pulse(...)` is present.
- xschem can exit 0 after a Tcl error; the kit checks that the deck exists and reads its log.
- The symbol's own texts (name, W/L, model) print on the drain/source side; a label on the body
  pin lands on them. Tie bodies by wire except on the pair.
