# Drawing conventions for schematics that read like a textbook

These rules make an agent-drawn (or hand-drawn) xschem schematic readable to a human designer.
A schematic exists to explain to other designers what the circuit is meant to accomplish; the
same file also feeds simulation and layout, but those uses come second and never excuse a sheet
that cannot be read.
They were written for an IHP SG13G2 bandgap buffer op-amp and then applied to some twenty sky130
and IHP cells and benches, each reviewed by a designer. Every rule below follows from two process
rules.

## The two process rules

1. **The picture is an input.** Before the first `C {...}` line, decide what the textbook drawing
   of this circuit looks like: where the rails run, which row each function sits in, where the
   pair and the mirrors stand, which way the signal flows. Borrow the conventions of a sheet that
   already reads well, including its symbol geometry. Place devices to that picture, not to a grid.
2. **The picture is an output.** Render the sheet headless (`xsch render`) and look at it
   as a reader would before calling it done. Fix every text collision and every wire that bends
   without a reason, then render again.

Before: the first drawing of the op-amp was a netlist with coordinates. Devices went on a coarse
grid, only the signal path was wired, every rail and bias pin got a label, and nobody looked at
the result. The netlist was right; the picture was never an input and never an output.

![opamp_sf as first generated](docs/img/opamp_sf_before.png)

After: the same netlist drawn to the rules below.

![bg_buf redrawn](docs/img/bg_buf_after.png)

A sky130 example drawn with this kit (examples/dabg_gm1):

![dabg_gm1](docs/img/dabg_gm1_sky130.png)

## Sheet layout

Rails are wires, functions live in rows, and the signal flows left to right. Supplies, bias and
inputs enter at the left edge; the output leaves at the right.

| Row (top to bottom) | What stands there |
|---|---|
| VDD rail | a wire from the VDD port at the left edge to the last PMOS source |
| PMOS row | load mirrors, PMOS current sources, second-stage PMOS; a follower hangs off the rail |
| compensation line | the first-stage output nets, Rz and Cc on the path to the second stage |
| differential pair | the pair with gates (bases) outward |
| tail | one node under the pair, straight down to the tail device |
| NMOS current-source row | the bias diode at the far left, then each sink under the stage it feeds |
| VSS rail | a wire from the VSS port at the left edge to the last NMOS source |

- **Alignment carries the reading.** A mirror device sits one device pitch sideways from the pair
  device it loads, so its drain line falls straight onto the pair's drain. A second-stage device
  stands directly above its sink. A reader follows a current by following a vertical line.
- **Fixed distances.** 30 units from a rail to the device lead; 40 units between parallel wires;
  pins on the 20-unit grid. A device body is never closer than one text height to another
  device's parameter block.
- **Width follows the signal.** Inputs on the left, output at the right edge; nothing doubles
  back across the sheet.
- **Text on the sheet.** One title (size 0.4) and a few note lines (size 0.25) above the VDD rail.
  Nothing else is written on the sheet except net names, the leg currents and the labels listed
  under *Wires versus labels*.
- **Text defers to the drawing.** The schematic is what the reader came for, and everything
  else on the page defers to it. Over the drawing, no line of text ends to the right of the
  drawing's rightmost pin: a longer note is wrapped, each line filled up to that x, and the
  block of notes grows upwards, away from the drawing.
- **A narrow sheet has its notes beside it.** The aim is the best use of the screen when the
  design is viewed. Notes wrapped over a narrow drawing make a tall page in which the drawing
  is small, so there the block stands to the right of the drawing, its top at the drawing's
  top, wrapped to a column. `Sheet.notes(notes, box, title)` chooses for a 16:9 screen: over
  the drawing, unless beside it shows the drawing at least a quarter larger. The placer calls
  it for its title and notes; a bench keeps them above, because its simulator blocks stand at
  the right.

## Device conventions

Each block is drawn the way the textbook draws it, so the reader recognises it before reading a
single parameter.

**Differential pair**
- Gates face outward. One input runs from the left edge straight into the left device's gate;
  the other comes in from the right into the flipped device's gate. Nothing is crammed between
  the two gates.
- Sources meet at one tail node directly below the pair, which drops straight onto the tail
  device's drain. Drains go straight up to the loads.
- Bodies carry a VSS (or VDD) label. This is the one place a body label is allowed, because the
  source is not on a rail.

**Current mirrors**
- All devices of one mirror stand on the same rail, same orientation, same height.
- The gates of a load mirror face each other (one device flipped) on one straight horizontal gate
  bus.
- The diode device shows its gate-drain short as a visible L-shaped tap from the gate bus down to
  its drain line. The short is drawn, never implied by a label.
- A bias mirror spread along a rail under the stages it feeds has an implied gate bus: one bias
  label per gate, each on a 40-unit stub, all pointing the same way. The reference diode shows
  its short as a wire from its drain around the outside to its gate, with the bias port on it.

**Bodies**
- Where the source is on a rail, the body is tied to the source by a 30-unit stub along the lead.
  No label.
- An isolated device (deep n-well, isolated p-well) has its well box drawn beside it on the
  wire it belongs to, with the well pins stubbed to their nets.

**Compensation**
- Rz and Cc lie on the line from the first-stage output to the second-stage gate, rotated so
  their leads are horizontal. The reader sees the Miller path as the one horizontal link between
  the two stages.

**Second stage and output**
- The second-stage device stands above its sink; its drain node is one vertical column with a tap
  to the follower's gate.
- The follower hangs from the VDD rail above its sink; OUT is the horizontal wire from its source
  to the right edge, and the sink, the well box and the OUT port all sit on it.

**What a design cell holds for simulation**
- Nothing that is there to measure: no 0 V source and no ammeter in a branch. It has no
  counterpart in the layout and splits one node into two names. A current inside the cell is
  read from the bench, as the current into a terminal.
- A loop that stability analysis opens is broken with a metal resistor of the PDK, any of
  them: it can exist in the layout as well.
- A source that injects an offset is permitted.

## Leg currents on the sheet

Every leg that carries a static current shows it as a text on the sheet, so a reader sees the
current budget without opening a result. A leg that carries none shows nothing, and no zero is
written: in logic, switches, drivers and level shifters it is understood that nothing flows at
rest, and a row of zeros hides the one leg that does draw.

- **Where.** Above the VDD rail wire for a leg that hangs from VDD, below the VSS rail wire for a
  leg that ends on VSS, centred on the leg's x. One annotation per rail connection; a leg whose
  current changes on the way down (a folded cascode: 2 uA from the PMOS source, 1 uA into the
  bottom device) gets one above and one below. A sub-cell instance gets its total supply current
  above its VDD pin.
- **What.** The design value by hand at the nominal corner, in uA (`2 uA`, `0.5 uA`,
  `2 uA (tail)`); a current that flows in one state only says which (`10 uA while Q is high`).
  Never a zero: a leg that carries nothing in steady state (a start-up leg, a logic gate) has
  no annotation. If the simulation disagrees with the hand value, the notes say so; the
  annotation keeps the design value.
- **How.** Size 0.25, same as the note lines; 40 units above the VDD rail, 15 below the VSS rail,
  nothing else on that line. `Sheet.leg(x, rail_y, text, below)` places them alike on every
  sheet, centred on the leg, and refuses a zero.
- **Why above or below the rail.** The rails are the one place on every sheet that is empty,
  horizontal and shared by all legs, so the currents line up as a row a reader can sum.

## Wires versus labels

A wire wherever a wire can go; a label only where a wire cannot. Signals are drawn explicitly
from source to destination, so the signal flow is what the reader sees. Control the reader need
not follow (trim bits, enables, bias currents, bias voltages) may arrive on short wire-stubs with
labels. Every label has a reason, and the reasons are few:

| Label | On | Why a wire would not do |
|---|---|---|
| VSS / VDD | the pair's body pins | the pair's sources sit at the tail node, not on a rail |
| IB (bias) | gates of a mirror spread along the rail, on 40-unit stubs | a gate bus would run the length of the sheet |
| VDD / VSS | a well-box pin beyond the end of the rail | the rail ends at the last device |
| trim bits, enables (T[4]..T[0], EN, PD) | the switch gates they drive, on short stubs | control, not signal: a bus to every switch would bury the signal path |
| bias voltages (vbp, vbn) | cascode gates, on 40-unit stubs | the reader follows the signal, not the bias |
| net names (d1, a1, tail, g8) | on the wires, in free space | for reading and probing, not for connectivity |

- **A pin is left along its lead.** A wire leaves a pin the way the pin's lead points: a pin on
  the top of a device is reached from above, one on the bottom from below, one on the left
  from the left, one on the right from the right. The wire continues the lead for at least one
  grid step and turns afterwards. A wire that lands on a pin from another side makes a corner
  at the pin, and the device no longer reads as standing in its branch. A schematic is there
  to tell another designer what the circuit does, not only to carry a netlist.
  `Sheet.vh(x, y, trunk_x, join_y)` leaves a top or bottom pin: along the lead to `join_y`, then
  across to the trunk; `Sheet.hv` leaves a side pin. Two cases are no corner: a device that
  hangs on a wire passing straight over its pin (lead and wire make a T), and a body strapped
  to its source along the device's own line.
- **No four wires in one point.** A crossing without a dot is two wires that are not
  connected; a connection is always a T. Four wires meeting in a dot make the reader stop and
  look for the dot, which is why Cadence warns of a solder dot on a crossover. Two branches
  that join one trunk from opposite sides therefore join it at different heights, 20 units
  apart.
- **Orientation.** `flip 1` puts a lab_pin's text to the right of its pin, `flip 0` to the left;
  `rot 1` makes it vertical. Point the text away from the device and into empty space.
- **One name per net.** A port and a differently named label on the same wire makes xschem keep
  the port name and float the other, silently. Net-name labels go only on nets without a port.
- **Name every net the netlist will show.** A wire left for xschem to name netlists as `net1`;
  every plot and every operating-point annotation of that node then reads v(net1), which means
  nothing in a design review, and the number can change between two netlist runs, which silently
  breaks any script that quoted it. This applies to a cell's internal nodes (an offset source's
  node, an emitter) as much as to a bench. Check: `xsch autonets deck.spice --subckts`
  reports none.
- **Symbol texts.** PDK symbols print their parameters on the drain/source side, which is exactly
  where a label on the body pin lands. So the body is tied by wire everywhere except the pair,
  where the overlap is accepted. Rotated passive symbols carry their texts with them; check them
  in the render.
- **Escaping.** A brace in a value, `\{vsup\}`, must be escaped in the `.sch` file or the
  netlister drops the whole instance with only a `SKIPPING` line to show for it. `Sheet` escapes
  for you.

## Buses

A multi-bit signal is one bus: one pin `T[4:0]` on the cell and on its symbol, and a bus wire
where it is drawn, never a row of scalar pins `T4 ... T0`. Its bits reach their devices through
a tap, or on a stub labelled with the bit, `T[3]`.

- **One notation per sheet: the colon form.** `T[4:0]` is the bus, `T[3]` one bit of it.
  xschem's two-dot form drops the brackets (`nb[57..1]` is `nb57 ... nb1`), so a sheet with
  `nb1` beside `nb[57..1]` leaves the reader asking whether the two are connected. They are.
- **The net on a pin has the pin's width.** A bus width mismatch is an error. A bus pin tied
  to a rail takes a bundle of that rail, `5*VSS`. xschem netlists a 5-bit pin drawn straight
  onto the net `VSS` the same way and says nothing; the bundle is what tells the reader that all
  five bits were meant.
- **Nothing floats unseen.** An output that drives nothing and an input that nothing drives are
  reported as warnings: the sheet passes, and the designer is told. A bit left open on purpose
  carries a no-connect (`devices/noconn`) as wide as the net it sits on, which ends the
  warning: one bussed no-connect `l1[2:0]` covers three open bits. A scalar one on a bus is a
  width mismatch.
- **A tap is a connector, not a connection.** `devices/bus_tap` with `lab=[4:0]` gives its
  tapped end the bus's name with that slice. Its bus end sits on the named bus and the slice is
  wired on from the tapped end; a pin wired to the bus end is on the whole bus.
- **Bussed instances.** `R[88:0]` is 89 elements, and a pin of it takes a net of 89 bits or
  one net shared by all. The end units of a string are single instances, so that the cell's
  pins are wired to a device. Names must not collide once expanded (`RB[3:0]` beside `RB2`).
  A note beside each bussed instance gives the count.
- Check: `xsch erc cell.sch`, a step of `xsch verify`. Errors, which fail the sheet: a width
  mismatch, a no-connect of the wrong width, a tap of bits its bus does not have, colliding
  names. Warnings, which do not: an open bit, a tap that connects nothing.

## What makes a mirror read as a mirror

A reader recognises a current mirror from four features before reading any text:

1. **A row on a shared rail.** All devices the same orientation, the same height, every source on
   the rail. Equal height is what lets the eye compare the widths.
2. **One straight gate line.** Every gate hangs on the same horizontal wire, and nothing else
   touches that wire.
3. **Exactly one visible diode.** One device has its gate shorted to its drain, drawn as a small L
   from the gate line to the drain. The reference current enters that drain from above.
4. **Outputs going straight up.** Each output drain rises vertically into the stage it feeds, and
   the ratio is readable from the device parameters.

What breaks the look: mirror devices at different heights; a gate bus that snakes around other
devices; the diode short hidden behind a label or a port; one device flipped differently from the
rest; a reference far from its outputs with neither a gate wire nor matching labels to tie them.

## Matched devices and ratios

What the sheet says about sizes is read as closely as the topology. These rules come from the
maintainer's checklist for new design engineers; each one shows on the drawing.

- **Matched devices are `m` multiples of one unit device**, never different finger counts: input
  pairs, mirror devices and current sources. The ratio reads from `m`, and layout gets units it
  can place common-centroid or interdigitated. An input pair has at least two units per side.
  Dummies follow the process convention: a mirror's dummies may be minimum W; a pair's dummies
  match W, and their L may be L_min.
- **A mirror's W is set by headroom alone.** In a mirror's current error W drops out
  (sigma(dI/I) = (2/Vov) sigma(dVth), with Vov proportional to 1/sqrt(W) and sigma(dVth) to
  1/sqrt(WL)); only L buys matching. A mirror device wider than 1.5 x the process minimum carries
  a note naming the headroom that needs it.
- **Current ratios of about 10 and more are not made with FET mirrors.** IREF x R1 = V1 and
  Iout = V1 / R2 with R2 = R1 / N: resistors match better and the result is smaller (a
  single-ended error amplifier with a source-follower output usually suffices). A large ratio on
  the sheet carries a note saying what it is for, usually a soft-start or calibration capacitor.
- **Resistor networks come from one unit resistor** in series and parallel. The unit is the
  middle value of the network and the smallest value is parallel units; that saves about 30 % of
  the segments against a smallest-value unit. For matching per area, more minimum-width unit
  segments beat fewer wider ones.
- **A longer L in a mirror** helps matching and white noise, does little for flicker noise, and
  costs bandwidth. Where either matters, the tool is a source-degeneration resistor, drawn in the
  leg between the source and the rail.
- **Low-voltage devices match best and give the most gm**, often only near L_min; a long
  low-voltage current source is then a stack of unit devices. A series protection FET lets a
  low-voltage pair see a higher-voltage input.
- **No bypass capacitor on a cascode gate node.** On an NMOS current source it couples ground
  noise straight into the output.
- **Bias crosses a chip as a current, not a voltage.** A block's bias pin is a current (IB), and
  the sheet shows the local diode that turns it into the gate voltage. A voltage needs two nodes
  to mean anything; a current is its own reference.

## Notes a reviewer expects on the sheet

Each item below is right in some designs and wrong in most. Where the sheet has one, a note
(size 0.25, beside the device or above the rail) says why, so the review starts from the reason
instead of the suspicion.

| Red flag | The note says |
|---|---|
| a large FET that is not a power device: a switch carrying little current | what the width buys (Ron x I, charge, ...); a switch that passes a voltage to be sensed gets a second, current-free sense switch so both stay small |
| a powerdown or test-mode switch above minimum size | why; the default is minimum size, built from the highest-voltage device of the subsystem, which saves level shifting and SOA worries |
| a mirror device with W > 1.5 x W_min | the headroom it needs |
| a current ratio of 10 or more through FETs | why resistors would not do |
| a thermometer-coded trim or DAC at 4 or 5 bits | what breaks with binary weighting here (a monotonicity requirement, usually) |
| a block made larger to drive a larger load | what degrades and why gain, range or frequency cannot fix it |
| a PMOS switch observing an internal node in test mode | why two series NMOS with an internal pulldown would not do (RDSON test of a high-side FET is the standard exception) |
| a memory element without a reset; a digital input used raw from another supply domain | the default is a reset, and a local two-inverter buffer on the local VDD/VSS |
| a thin-oxide input pair whose gates sit at different voltages in powerdown | the BTI (NBTI/PBTI) drift budget, or the equaliser that removes the difference |

## Testbench sheet

The bench shows the loop at a glance: the DUT in the middle, stimulus on the left, load on the
right, the feedback drawn as a visible wire loop.

- **DUT symbol in the centre**, pointing right, with INP on top and INN below, so unity-gain
  feedback is a loop from OUT around the bottom and back up into INN.
- **Supplies in one column at the left**: the supply source and the bias current source, each
  with one label. Those labels, the ground and the wire names of the next bullet are the only
  labels on the sheet.
- **A 0 V source in series with the DUT's supply pin** so its current is measured apart from the
  bench's own (the bias source hangs from the bench side). It is oriented so the DUT current
  reads positive, it has a fixed name the measurements can refer to, and it is where the DUT's
  current shows when the operating point is annotated on the sheet. In a bench anything that
  measures is fine, a 0 V source or a current probe; the rule against them is for design cells.
- **Every bench wire carries a name.** The wire from that source to the DUT's supply pin is
  `VDD_DUT`, the bias-pin wire is `IB` (the DUT pin's name), and bench-internal nodes are named
  for their function (`VCM`, `VIN`, `FB`, `INN`). On a vertical wire use a lab_pin at a point
  clear of neighbouring labels; on a horizontal run a lab_wire.
- **Load on the OUT wire to the right**: CL and ILOAD side by side, so a reader sees what the
  output drives.
- **Parameterised values** `{vsup}`, `{cl}`, `{iload}` so the same sheet serves every corner and
  sweep from the simulator's parameter set; a pulsed source carries its offset inside the pulse
  levels, because a `dc` value is ignored in transient when a `pulse(...)` is present.
- **The simulator block writes the operating point** to a raw file (`write <bench>.raw` after
  `op`), so that it can be annotated on the sheet.
- **Collisions are solved by moving the device**, never by moving a label onto a wire: when a
  source's value text hits a label, the DUT and the supply column move apart.

## Block symbols and the top level

- **A revised block never puts a new pin where a removed pin stood.** A stale connection then
  dangles visibly instead of landing on the wrong net.
- **A major block's symbol carries tie-high and tie-low outputs on its left edge**, so instance
  defaults are set with a wire and a pad voltage never reaches a gate directly (a CDM violation).
- **Layout notes travel with the pins.** Shielding and current capacity are conveyed by the
  pin-name convention, so they survive instantiation in larger blocks; a note on the block's own
  sheet does not.
- **The top-level schematic reflects the floorplan.** Blocks and pins sit where the layout will
  put them; a divider or converting resistor that must return to the bandgap's ground shows its
  own dedicated ground pin and wire.

## Before calling a drawing done

- [ ] Rendered and looked at, at the zoom a reader would use.
- [ ] No text overprints another text or a wire, except the accepted pair-body labels.
      (`xsch overlaps` lists the candidates; the render decides.)
- [ ] Every rail-connected device reaches its rail by a wire, body stubbed to source.
- [ ] Pair gates outward; mirror gates on one straight bus; one visible diode tap per mirror.
- [ ] Every leg that carries a static current has it above the VDD rail or below the VSS rail;
      no leg says zero.
- [ ] Every pin is left along its lead (top from above, bottom from below, left and right from
      their sides), no four wires meet in one point, and no text passes the drawing's rightmost
      pin (`xsch style cell.sch` reports nothing).
- [ ] Labels counted, and each one has a reason from the table under *Wires versus labels*;
      signals are wired source to destination.
- [ ] Matched devices are `m` multiples of a unit, and every applying row of *Notes a reviewer
      expects on the sheet* has its note.
- [ ] Netlist compared with the previous version (`xsch guard old.spice new.spice`):
      EQUIVALENT, so the redraw changed only the picture. Instance order is preserved, because
      the simulator's numbers depend on it.
- [ ] No auto-named net in the netlist (`xsch autonets deck.spice --subckts`).
- [ ] A design cell holds nothing that is there to measure (no 0 V source, no ammeter), and a
      loop break in it is a PDK metal resistor.
- [ ] A multi-bit signal is one bus pin on a drawn bus, in the colon form, and every pin sits
      on a net of its own width (`xsch erc cell.sch` reports no error). Each warning it prints
      is a pin that floats: it is connected, put under a no-connect of its net's width because
      it is open on purpose, or told to the designer.
- [ ] Nominal simulation re-run; the numbers are identical to the last recorded ones.
