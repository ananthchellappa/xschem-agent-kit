---
name: xschem-draw-bench
description: Draw an xschem testbench sheet for a cell (supplies, bias, stimulus, load, feedback loop, DUT) that reads at a glance, with every node named in plots and netlists. Use when asked to create or fix a testbench / bench schematic for xschem, or when a bench's netlist shows auto-named nets such as net1 on the DUT's supply or bias pins.
---

# Draw an xschem testbench

`xsch` is the kit's command line, on PATH with the plugin. Once per project:
`xsch init --xschem-claude <checkout> --pdk sky130A --lib mylib=lib/mylib` (it also puts the
workarea's model directories in the rc, which a bench's netlist names). The bench rules are
`xsch conventions testbench`.

## 1. Describe the bench; the template draws it

A bench is its netlist: the DUT with the net on each pin, then the elements. Write that as a
short script and run it with `xsch run gen_tb.py`:

```python
from xsch.bench import Bench
from xsch.pdk import sky130

b = Bench("tb_ota", sky130)                                   # ground is net 0; gnd="GND" for another name
b.dut("x1", "mylib/ota", INN="OUT", VDD="VDD_DUT", VSS="0")   # PIN=net; a pin not named is on the net of its own name
b.devices("""
    VSUP  V VDD 0        value={vsup}
    VDUT  V VDD VDD_DUT  value=0 savecurrent=true
    IB    I VDD IB       value={ib}
    VIN   V INP 0        value="pulse({vcm} {vcm+vstep} 1u 1n 1n 1 2)"
    CL    C OUT 0        value={cl}
    ILOAD I OUT 0        value={iload}
""")
b.params(vsup=5, vcm=2.5, vstep=0.1, ib="5u", cl="2p", iload=0)    # .param lines, shown on the sheet
b.corner("tt")                                                # the PDK's model block
b.code("SIM", ".control\nsave all\nop\nwrite tb_ota.raw\nprint v(out) i(vdut)\n.endc")
print(b.write("lib/mylib"))
```

Lines are `NAME KIND net net key=value`: kinds `V I R C L` from the devices library, or a kind of
the PDK module; a value with spaces is quoted. Instances are written in the order of the
`dut()` and `devices()` calls, which is the netlist order; for a redraw keep the old order.
Another sub-cell is `b.block(name, symbol, {pin: net})`; `b.title()` and `b.note()` add text
over the drawing, wrapped at its rightmost pin.

The DUT stands in the middle as its symbol is drawn. Where an element goes follows from what
it connects; the side of each DUT pin is read from the symbol:

| the element connects | it is drawn |
|---|---|
| a top pin, alone on that net, to the supply | **meter**: on the pin, the wire between them named |
| ground, the nets the top and bottom pins need, or two of those; the supply and a left pin's net | **supply**: one row at the left under the supply wire; a bias source's other lead runs below to its pin |
| a bottom pin's net to ground | **bias**: under the pin when it is alone there and has room, else in a row lower left, wired in the pins' order |
| a left pin's net to ground | **stimulus**: under the pin's line. Sources in series stand as a stack; R, C or L in series lies on the line; two inputs that reach one net (a common-mode source) are joined below it |
| a right pin's net | **load**: the same at the right |
| a right pin's net to a left pin's net, or both pins on one net | **loop**: around the bottom, the elements lying on the bottom run |
| none of these | **aside**: at the right, a label on every lead |

Ground is a ground symbol under every lead that goes there. Every other net is wired and
carries its name once. The drawing's own connectivity is checked against the description, as
with a cell. The report names each element's zone, then what is not as the rules want it:

```
placed 6 elements around x1 (mylib/ota): supply VSUP IB; meter VDUT; stimulus VIN; load CL ILOAD; loop: a wire on OUT
5 nets, 5 wired, 0 by label; the drawing's connectivity is the description's
by label: CK (x1.CK VCK.p)          <- only when a terminal got a label: no wire of the template reached it
```

A `by label` or `aside` entry is a place to look at on the render. Usual causes: an element
between two pins of one side, a pin beside a metered pin whose wire would run through the
meter's name, a filter element in series in the supply.

## 2. What the template cannot decide

- **The meter.** A 0 V source `VDUT` between the bench supply and the DUT's supply pin, its `p`
  on the bench side so the DUT's current reads positive, `savecurrent=true`. The bias source
  hangs from the bench side, so the meter reads the DUT alone. `savecurrent` writes
  `.save i(vdut)`, which makes ngspice save nothing else: start the control block with `save all`.
  The meter belongs to the bench: it is where the DUT's current shows when the operating point
  is annotated on the sheet, and a bench may hold any measuring element. For that, the control
  block has `write <bench>.raw` right after `op`, and the simulator runs in `xsch_out`.
- **A current inside the DUT** is read from the bench, with nothing added to the cell. On an
  ngspice with terminal probes (`echo $probe_version` in a control block prints a number), the
  line `.probe I(x1.xmn1:d)` in a code block gives the vector `x1.xmn1:d#branch`, the current
  into that terminal; a PDK FET is the X instance with terminals `d g s b`, a sub-cell's are its
  pins (`I(x1:VDD)`). A misspelt name is dropped with one line in the log: check the vector.
- **Names for function.** `VDD_DUT` on the meter's wire, `IB` on the bias-pin wire, `VCM`,
  `VIN`, `FB`, `INN` for bench-internal nodes. A net is named by what you call it in the lines.
- **Parameterised values** (`{vsup}`, `{cl}`) with `b.params`, so one sheet serves every corner
  and sweep. A pulsed source carries its offset inside the pulse levels: a `dc` value is ignored
  in transient when `pulse(...)` is present.
- **The DUT's view.** `b.dut(..., attrs={"schematic": "ota_extracted.sch"})` keeps the bench for
  the extracted view or a behavioural model.
- **One deliberate violation.** Where the flow has a safe-operating-area check, keep a variant
  that violates a rating on purpose, so the check is seen to fire.

## 3. Verify

```
xsch verify lib/mylib/tb_ota.sch                              # netlist, auto-named nets, collisions, render
xsch verify lib/mylib/tb_ota.sch --against old/tb_ota.spice   # a redraw: guard EQUIVALENT, only names changed
(cd xsch_out && ngspice -b tb_ota.spice)                      # the deck runs as netlisted, beside itself
xsch render lib/mylib/tb_ota.sch --annotate                   # xsch_out/tb_ota_op.png: the operating point on the sheet
```

Look at the render before calling it done. A collision is solved by changing the description
(a shorter value text, another net name), never by moving a label onto a wire.

## What the template does not draw

Add it by hand after `sheet = b.build()`: `b.xy("VIN", "p")` gives a pin's position, then
`sheet.wire(...)`, `sheet.lab(x, y, "FB", wire=True)` (a name on a horizontal run),
`sheet.lab(x, y, "VDD_DUT", flip=1)` (beside a vertical wire, text to the right),
`sheet.gnd(x, y)`, and `sheet.write(path)`. A whole sheet by coordinates uses the same `Sheet`
calls (`xschem-draw-cell` skill, section 2).
