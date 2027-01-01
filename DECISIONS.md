# Decisions

Rulings by the repository owner that shaped this kit (2026-12-19; #12 to #15 were given while a
trimmed reference with a trim bus was drawn with the kit, and confirmed on 2026-12-29; #16 and #17 on
2026-12-30; #18 to #22 on 2026-12-31, in the owner's review of a level shifter drawn with the
kit, relayed by the session that drew it, and the second sentence of #18 said to this session).

| # | question | ruling |
|---|---|---|
| 1 | where the kit lives | its own public repository, `xschem-agent-kit`, owned by its own agent session; made public once the conventions document and the examples exist |
| 2 | licence | Apache-2.0. The kit holds Python, Markdown and skill files and no xschem code; nothing is copied from xschem or its forks |
| 3 | first example | `dabg_gm1` (an npn-input folded cascode with swapped PMOS current sources, sky130A) with its switch sub-cell |
| 4 | prior readability analysis of a sibling project | ideas only; the kit re-implements the checker and the placer from scratch |
| 5 | conventions document | exported from the designer's drawing-rules document, with its before/after renders |
| 6 | who builds the collision checker and the template placer | the kit's owner session |
| 7 | prototype files of the sibling project | treated as derived from confidential material; nothing copied |
| 8 | platforms | Linux and other Unix systems; native Windows is not supported. Commands are written `python3` |
| 9 | which xschem | xschem-claude, the freely available build, is the default and the only xschem the kit supports or tests. Features of the premium build (instance groups, for one) are optional extras |
| 10 | instance groups | belong in the kit, and the `xgroups` attribute is described publicly: the premium build enforces groups, but the format is backward compatible, so a sheet that carries them is still read and netlisted by xschem-claude. The kit writes groups and checks them without any xschem |
| 11 | what the tools are for | people who have Claude build schematics that are readable by xschem and acceptable to a designer; the kit should let Claude do it with as few tokens as possible: installable as a plugin, one call where there were six, short reports, no paths to repeat. The marketplace is named `xschem-claude`, its owner and the plugin's author `ananthchellappa`, and the install source is `ananthchellappa/xschem-agent-kit` (confirmed 2026-12-19) |
| 12 | floating pins | always reported, outputs included: an output that drives nothing is a finding like an input that is not driven. Only a no-connect placed on a bit ends its report. How it counts: #16 |
| 13 | bus widths | a pin whose width is not its net's is an error, as it is in Cadence |
| 14 | a no-connect on a bus | one bussed no-connect covers the bus when its width is the bus's; one of another width is a width mismatch |
| 15 | a set of like signals | is a bus: a trim word is one pin `T[4:0]` and one bus wire, not pins `T0`, `T1`, ... |
| 16 | severity of a connectivity finding | "error only for mismatched bus widths when things connect and warning for floating". An error fails `xsch verify`; a warning is printed and the sheet passes. 0.2.0 failed on both |
| 17 | simulation hooks | "we don't want simulation hook clutter aimed at measurement" inside the design: no 0 V source or ammeter to read a current. Inside the design a loop is broken with a metal resistor of the PDK (any), because it can also exist in the layout. Injecting offsets is permitted. In a testbench anything is fine (a 0 V source, a current probe); the bench keeps the meter on the DUT's supply pin, which also lets the DUT's operating-point current be annotated on the bench sheet |
| 18 | how a wire reaches a pin | "If a pin is on the "top" side of a component, the wiring should approach that pin vertically! That is more aesthetic. The purpose of a schematic is to convey to other designers what the circuit is trying to do (NOT just capture information for netlisting or for a layout designer!)." It holds on every side and is not to be asked side by side: "How would a bottom pin or left pin or right pin (speaking of edge) be approached?" A wire leaves a pin the way the pin's lead points |
| 19 | zero currents | "Don't annotate 0 for currents! For "digital" circuits and things like level-shifters, it's understood there's not static current consumption." A leg shows a current only when it carries a static one |
| 20 | text and the drawing | a note of one long line "is too long! It should be two lines! Extent horizontally of first line should be upto the X-ordinate of the Q pin (the schematic is what readers what to look at - everything else on the page should defer to the schematic as much as possible)" |
| 21 | four wires in one point | "four-way junction : to be avoided - it's the reason Cadence warns "solder dot on crossover". The old hand-drawn schematics used to draw a "jump" when wires that weren't connected had to cross each other in the drawing. Now, if there's no solder dot, it's understood that they are NOT connected. The problem with the four-way junction - it imposes a higher cognitive burden - poor UX" |
| 22 | a very narrow sheet | "ultimately, we wish to make best use of screen space when user views the design - so, in that case, side-by-side is best": its notes stand beside the drawing, not wrapped over it |

Design decisions taken while seeding the kit:

- **Generate readable, verify by equivalence.** Wired drawings are what designers read; label-style
  sheets (a stub and a net label on every pin) are what a text-editing agent handles safely. The
  kit draws wired and proves the drawing with a netlist guard, so an off-by-one coordinate shows up
  as a DIFFERENT verdict instead of a silent open or short.
- **The guard compares in order under a computed net mapping.** xschem's netlister walks instances
  in file order and auto-names unlabelled nets in discovery order; a redraw therefore renames local
  nets while keeping device lines in place. Reordering elements moves ngspice's transient results at
  about the 1e-4 level, so lines are compared in order, never as sets.
- **Flat library layout by default** (`<lib>/<cell>.sch`); nested
  (`<lib>/<cell>/schematic/<cell>.sch`, the layout of xschem-claude's own libraries) on request.
  xschem-claude's registry reads both.
- **Symbol geometry is read, never memorised.** Pin positions, boxes and texts come from the `.sym`
  files at run time (`xsch symbol`, `xsch pins`).
- **Text extents are estimates.** Since 2026-12-31 from what xschem-claude draws: 52 units per em
  per unit of size in the system's sans-serif, with the advance widths of DejaVu Sans built in
  (HANDOFF.md has the measurement). The render is still the judge.
- **Headless hygiene.** Every xschem run gets a throwaway HOME and no inherited DISPLAY; the exit
  code is not the verdict (the deck or PNG must exist); every run has a timeout.

Design decisions taken with the connectivity check (2026-12-29), by the owner session:

- **Connections are counted per bit, on the sheet and in the deck.** The sheet is read without
  xschem, so a finding names the instance, the pin and the bits; the deck xschem wrote then has
  the last word on a named net. A floating bit cannot go unreported, and a connection the
  reading cannot see (a net taken from an attribute, a net an expression reads) cannot put a
  line in the report.
- **Bus semantics are measured on xschem-claude, not assumed**: label expansion, a tap's net
  name, the bit a bussed instance's pin takes. HANDOFF.md records what was measured.
- **An empty body fails until the project accepts the cell.** A cell whose body is a Verilog-A
  file netlists as an empty `.subckt`, which is also what a forgotten schematic looks like. The
  report says which of the two it found, and `external = <cell>` in `xsch.ini` accepts the cell.
- **What ruling #16 does not name is classed by what it does to the netlist** (the session's
  classes, accepted by the owner on 2026-12-30). Errors: a no-connect of another width than its
  net, a tap of bits its bus does not have, two elements with one name, an empty sub-cell:
  the netlist is then not what the drawing says. Warnings: every tap that connects nothing,
  its bus end on an unnamed net included: something is left open.
- **A pin with nothing drawn on it still fails, through `autonets`.** Its net has no name, and
  "no auto-named net" is the older rule. A no-connect clears it, and a forgotten wire is caught.

Design decisions taken with the drawing rules #18 to #22 (2026-12-31), by the owner session:

- **A style finding is a warning in `verify`.** It is printed and counted, and the sheet passes:
  a drawing fault leaves the netlist right, and the owner's older sheets carry many.
  `xsch style` alone exits 1 on one.
- **Which way a lead points is read from the symbol's drawing**: the straight line that ends on
  the pin, else the edge of the box the pin stands on, else where it lies from the origin.
- **Two cases are no corner at a pin**: a wire that passes straight over it (a device hanging
  on a rail: lead and rail make a T), and a strap to another pin of the same device (a body
  tied to its source along the device's own line, which the drawing rules ask for).
- **A leg without static current shows nothing, a start-up leg included.** The earlier text
  asked for `0 (start-up)`; #19 forbids the zero and names no exception.
- **Where a sheet counts as narrow is computed**, for a 16:9 screen: the notes go over the
  drawing unless beside it the drawing is shown at least a quarter larger. Beside means to the
  right (the ports and their names hold the left edge), the block's top at the drawing's top,
  160 units from the rightmost pin, in a column of at least 300 units. With these numbers the
  reviewed level shifter keeps its notes over the drawing, as the owner had them.
- **The placer moves one side of a trunk by 20 units** where four wires would meet: the owner's
  own edit put the two branches 20 units apart.
- **The text-width table is built in**, not read from the machine's font, so that a generator
  writes the same file on every machine.
