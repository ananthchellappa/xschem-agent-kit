# Handoff from the seeding session (2026-12-19)

Written by the agent session that drafted the kit, for the session that owns this
repository. Everything here was run on the seeding machine on 2026-12-19; nothing is committed.

## What exists and what was verified

- `xsch/` (about 900 lines): parser with exact round trip, Sheet and symbol writers, geometry
  from `.sym` files (rotation verified against xschem's ROTATION macro), headless netlist runner,
  deck reader, equivalence guard, auto-net report, overlap estimate, Xvfb render, CLI, sky130
  device helpers. `python3 -m unittest discover -s tests`: 10 tests pass.
- `examples/dabg_gm1`: the generator writes `examples/lib/xk/dabg_gm1.{sch,sym}` (flat layout);
  `dabg_sw4.{sch,sym}` is the switch sub-cell it instantiates. Netlisted with the xschem-claude
  binary through a registry rc: no `IS MISSING`, no auto-named nets. **Guard against the
  hand-placed original of the same cell: EQUIVALENT, 25 element lines, four renames**
  (`net1->b1`, `net2->e1`, `net3->e2`, `net4->g2`; see `examples/dabg_gm1/guard_output.txt`).
  Rendered (`examples/dabg_gm1/dabg_gm1.png`) and looked at.
- `python3 -m xsch overlaps` on the example reports three candidates, all real on the render:
  VOSP's value text touches the VDD rail, VOSQ's long `pwl(...)` text crosses the VSS rail, and
  the model texts of the two followers MN5/MN6 nearly touch. The first two are the stimulus
  sources' texts; a designer would shorten the stimulus for the drawing. Left as they are so the
  example shows the checker finding something true.
- `CONVENTIONS.md` is the designer's drawing-rules document generalised (IHP-specific remarks
  kept where they illustrate a rule), with its before/after renders and a sky130 example render.

## Not verified

- **Measure neutrality of a pure net renaming.** Known: reordering device lines moved ngspice
  transient measures by about 1e-4 relative. Unknown: whether renaming nets alone moves anything
  (ngspice is believed to number nodes by first appearance). One run of the original and the
  renamed `dabg_gm1` in a bench would settle it; record the answer in DECISIONS.md.
- Text extents: the estimate uses xschem's vector-font advance (40 units per character per unit
  size). Cairo's fonts differ by roughly 20 %. Calibrate against a render when the exact checker
  comes.

## Open work, in the order that pays

1. **Collision checker with exact extents (M2).** Option: a live headless xschem driven over Tcl
   (`xschem select text N; xschem get bbox_selected` per sheet text; `instance_bbox` per
   instance) under Xvfb, since text extents depend on the font backend. Symbol-internal texts
   cannot be queried one by one with those commands; see what else xschem-claude offers, or
   keep the estimate for those or render-diff.
2. **Template placer (M4).** Describe a cell as rails + legs (ordered devices per leg, with node
   names) and let the tool assign columns and draw the wires per CONVENTIONS.md: mirror row,
   pair + tail, cascode stack, bench. Left half described, right half mirrored, instance order
   preserved, guard fallback to label style when no template fits. Estimate from a sibling
   project for one cell family: 4 to 5 days; unchecked.
3. **More PDK helpers** (IHP SG13G2, GF180) in `xsch/pdk/`, each a thin attribute-set wrapper
   like `sky130.py`.
4. **Examples**: a bench drawn to the bench rules (VDUT ammeter, VDD_DUT / IB / FB / INN labels)
   and an IHP cell.
5. **Optional MCP server** over a live xschem process (place, query pin coordinates and boxes,
   netlist, render). Only worth it once step 1 shows the Tcl round trips are needed often.
6. **Red-flag lint.** A `redflags` command that reads W, L and `m` of every FET on a sheet and
   flags: a switch (a FET whose gate is a trim, enable or clock net) above minimum size; a
   mirror device with W > 1.5 x W_min (per-PDK table in `xsch/pdk/`); a FET current ratio of 10
   or more read from `m` on one gate net; matched devices sized by `nf` instead of `m`. It
   prints the items that need a note on the sheet (CONVENTIONS, *Notes a reviewer expects*).
7. **Buses in the two templates.** The placer and the bench template do not hold a bus pin or a
   bussed instance (their self-check, `xsch.connect`, reads names as scalars; `xsch.erc` has
   the bus reading to build on). Wanted with it: in a bench, a block in the stimulus chain
   (source, converter, bus, tap, DUT bus pin) and DUT pins left open on purpose
   (`b.dut(..., open="D[7:5]")` drawn as a tap and a no-connect of that width); in a cell, wires
   to a sub-cell block's pins where a pin faces a lead or a rail, and regular structures as
   primitives that write their own bundles (a series string with taps and single end units, a
   binary select tree, a bank of like devices).
8. **Project commands.** `xsch rename OLD NEW` for a library or a cell (move, registry line,
   every instance reference, the text mentions it left alone listed, each touched sheet proved
   EQUIVALENT); `xsch where-used LIB/CELL` and `xsch deps SHEET` from the instance records.
9. **Generated sheets and hand edits.** `Sheet.write` stamps what it wrote and refuses to
   overwrite a sheet edited since; `xsch status` lists such sheets; `xsch run GEN.py --out DIR`
   writes elsewhere; `xsch diff A.sch B.sch` in circuit terms (instances added, removed, moved,
   re-parameterised, and from the two netlists which pins changed net).
10. **xschem's own voice.** `xsch tcl SCRIPT [SHEET]` (a Tcl script in headless xschem with the
    kit's hygiene and absolute paths), and the netlister's messages (`xschem netlist -messages`)
    in `xsch netlist --messages` and as a line of `xsch verify`.
11. **Smaller.** A guard option that ignores brackets in element names (`RT30` against `RT[30]`)
    and reports a sub-cell's port-order change separately; in `xsch.ini`, `layout = nested` for
    the writers, an `env` line, and `xsch init --ini-only`; `write_sym(shape="amp")`; two
    reviewer-note rows (an ideal amplifier in a DC loop carries its output limits; a tap-select
    trim states the junction leak of its tree at the top temperature).

## Since the handoff (2026-12-19, the owning session)

- The owner ruled that xschem-claude is the only target (DECISIONS.md #9). The item "verify on
  another xschem" is gone from both lists above.
- `examples/xschemrc.example` now registers the libraries through xschem-claude's registry
  (`examples/library.defs` for `xk`). The recipe in CLAUDE.md was run with it against the
  checkout's own libraries: clean netlist, no auto-named nets, render byte-identical to the
  stored one.
- The guard no longer lists unchanged subcircuit nets as renames; `overlaps` exits 2 with
  `INCOMPLETE` when a symbol is not found; text widths are measured unescaped.
- Instance groups (DECISIONS.md #10): `Sheet.group`, `xsch/groups.py`, the `groups` command and
  `skills/xschem-groups`. Tried on a scratch copy of `dabg_gm1` with six groups: same deck on
  xschem-claude, and the premium build reads the groups with nothing to report. The example
  now carries seven groups, approved by the owner: same deck and render as before, the guard
  against the original unchanged, and nothing for the premium build to report. An eighth,
  `mirror_src` (MP0 MP1 MP2, `L nf`), was added when the premium build's guide covered a mirror
  whose ratio is in `W`: same deck and render again, eight groups read there with nothing to
  report, and an `L` edit on MP0 alone refused.
- Made usable by others (DECISIONS.md #11): a marketplace manifest, `bin/xsch` on Claude's PATH,
  `xsch.ini` and the library registry read by the kit, and the commands `init`, `run`, `verify`,
  `conventions`. Tried as an outside user would: a fresh project set up with `xsch init`, a cell
  generated and verified in one call; `init`'s rc netlists a device of each of the three PDK
  workareas. Not tried: an install from a published marketplace (the repository is not public).
  22 tests pass.
- **The template placer (item 2 above) exists**: `xsch/place.py` with `xsch/connect.py` as its
  self-check, `KINDS` and `device()` in `xsch/pdk/sky130.py`, and `examples/miller_ota`. What
  was run on xschem-claude: a five-transistor OTA and the two-stage Miller OTA (each device's
  nets in xschem's netlist equal the description's; renders looked at), and `dabg_gm1`
  described to the placer (21 devices, 10 columns, the switch as a block, both test sources in
  series with their gates): EQUIVALENT to the netlist of the hand-drawn example, 25 element
  lines, no renames. 29 tests pass. Still open under item 2: a bench template (DUT in the
  centre, stimulus left, load right); wires to a block's pins (they get labels today); the
  device kinds of IHP SG13G2 and GF180 (item 3); horizontal devices other than a gate's series
  source and a chain between two nets; a four-pin FET's bulk on a net that is not its source's
  gets a label. Sheets come out wider than a hand drawing (the estimated text boxes set the
  column pitch).
- **The bench template exists (2026-12-20)**: `xsch/bench.py` (`Bench`, on the placer's
  description half and its self-check), `Sheet.gnd`, `CORNER` in `xsch/pdk/sky130.py`, and
  `examples/tb_miller_ota`. `xsch init` now carries the workarea's model directories into the
  rc, and the deck reader keeps a `.control` block out of the element lines. What was run on
  xschem-claude: fourteen benches around the two example cells and a placer-made 5T OTA
  whose bias pin is at the left (unity gain, inverting with a
  series resistor and R parallel C feedback, non-inverting, open loop through an inductor,
  stacked sources, a pull-up load, a source between two inputs, a series output resistor, a
  supply filter, a bias sink under its pin, a two-resistor feedback chain, leftovers, and a
  fully differential bench with clock, bias and common-mode sources). For each, every element's
  nets in xschem's netlist equal the description's, the order is kept, and no net is
  auto-named; all renders were looked at. The example bench also runs in ngspice-55 (2.500 V
  out on 2.5 V in, 51 uA through the meter, 2.600 V after a 100 mV step). 37 tests pass. Open:
  an element in series in the supply other than the meter stands in the supply row with a
  label on its DUT-side lead; an element between two pins of one side gets a label on its far
  lead; a pin beside a metered pin can lose its wire to the meter's name (a label instead);
  elements with more than two leads and a second sub-cell stand aside with labels; lying
  elements print their texts turned, as xschem turns them. CONVENTIONS.md says the supplies
  stand in one column, each with a label; the template draws them in a row under one named
  supply wire, which is the owner's to rule on.
- **Connectivity check and buses (2026-12-29).** Suggested by a session that drew a trimmed
  reference with the kit (a resistor string, a select tree, a trim bus, a bench with a converter
  on the bus); items 7 to 11 above are the rest of its list. New: `xsch/bus.py` (bus notation),
  `xsch/erc.py` and `xsch erc`, the `erc` step of `xsch verify`, `Sheet.bus`, `Sheet.tap`,
  `Sheet.noconn`, `Sheet.inst` and the PDK helpers returning the placed pins, *Buses* in
  CONVENTIONS.md. `autonets` now also takes `netN_K` (a bit of an unnamed bus) and leaves out a
  net under a no-connect. Measured on xschem-claude, not assumed: `xschem expandlabel` on 17
  label forms equals `bus.expand`; a tap's net name on 9 label forms (a slice or digits append
  to the bus's base name, anything else is taken as a name); bit assignment of bussed instances
  on 9 width combinations (element k, pin bit j takes net bit (k*W + j) mod the net's width); an
  open bus pin netlists as `net1_7 ... net1_0`; a scalar no-connect on an 8-bit pin shorts its
  bits into one net. On eight test sheets from that session and six probes of mine, each finding
  agrees with the deck, the two correct sheets pass and the six faulty ones fail with the fault
  named; the kit's three examples and `dabg_sw4` still PASS. First use on a real bench found
  its wiring fault and raised two false alarms, both fixed: a net that an expression reads
  (`v(INP)` in a behavioural source's value) now counts as connected, on the sheet and in the
  deck; a cell whose body is a Verilog-A file is reported as such, and a project accepts it
  with `external = <cell>` in `xsch.ini`. 51 tests pass. Open: the check
  descends into every sub-cell that has a schematic, a PDK library's cells included, so a
  finding there fails the user's sheet; `spice_ignore=short` is read as "not an element"; it
  does not check that one sheet uses one bus notation. The rulings behind the rules reached this
  session second-hand; the owner confirmed them on 2026-12-29 and they are DECISIONS.md #12 to
  #15.
- **Severity of the connectivity findings (2026-12-30).** A later ruling of the owner, relayed
  by the session that draws with the kit: an error only for a width mismatch where things
  connect, a warning for what floats. `erc.Finding` carries the class. `xsch erc` leads each
  line with `error:` or `warning:` and exits 1 only on an error; `xsch verify` shows warnings
  under an `erc ok` line and ends `PASS with N warning(s)`. Classed by this session:
  a no-connect of another width, a tap of bits its bus does not have, colliding element names
  and an empty sub-cell stay errors; every tap that connects nothing is a warning. Unchanged:
  a pin with nothing drawn on it still fails, through `autonets`, because its net has no name.
  Run again on the test sheets of 12-29 with xschem-claude: the two with unused, named outputs
  pass with one warning; the width, no-connect and tap-slice faults fail as before; the sheet
  with the load on a tap's bus end shows four warnings and fails only through `autonets`.
  The owner confirmed the ruling, these classes and the unwired-pin behaviour on 2026-12-30:
  DECISIONS.md #16 and the two design decisions under it.
- **Simulation hooks (2026-12-30, DECISIONS.md #17).** The owner's rule, given after a session
  that draws with the kit had put 0 V meters into two design cells: nothing in a design cell
  that is there to measure, a loop break is a PDK metal resistor, an offset source is
  permitted, a bench may hold anything. It is in CONVENTIONS.md (*Device conventions*, the
  bench's meter bullet, the checklist) and in the draw-cell, draw-bench and groups skills.
  New for it: kind `res` with `model=res_generic_m1` (to `m5`, `l1`) is a two-lead metal
  resistor, and `sky130.res_metal` for a generator by coordinates. Checked on xschem-claude
  with a five-transistor amplifier whose feedback input goes through such a resistor: PASS, and
  the deck line is `RBRK INN fb sky130_fd_pr__res_generic_m1 W=1 L=1`. Looked at both ways:
  in a column of its own it draws cleanly; left out of the columns it lies in the gate's line
  and the model name, one of the symbol's four text lines, overprints the port label above
  (`verify` lists it as an overlap candidate). The skill says to give it a column; the placer
  does not yet make room for a lying device's texts.
  Measured on the ngspice of the seeding machine (an enhanced build; `echo $probe_version`
  prints 1), on the bench example: `.probe I(x1:VDD)` gives `x1:vdd#branch`, equal to
  `i(vdut)`; `.probe I(x1.xmn1:d)` gives a transistor's drain current one level down; a probe
  of a name that does not exist is dropped with one log line and exit 0. A stock ngspice was
  not tested, and whether the kit may rely on that build is not ruled; the bench skill states
  the condition. Operating-point annotation, which is why the bench keeps its meter: after
  `xschem annotate_op <raw>` xschem-claude resolves the meter's current text (`xschem translate
  VDUT @spice_get_current` gives 51.28u), and with `set ::annot_show 1` before the print (it
  is 0 in a headless run) the value is drawn at the meter in the PNG: looked at, 51.28u
  between `VDUT` and its value. Built on that: the bench example, the template's docstring and
  the skill write the operating point (`write <bench>.raw` after `op`), the simulator is run
  beside the deck, and `xsch render SCH --annotate [RAW]` prints the sheet with it
  (`<outdir>/<cell>_op.png`; it refuses a missing file and one that gives no operating point).
  `examples/tb_miller_ota/tb_miller_ota_op.png` is that render. The stored plain render was
  replaced, since the simulator block gained a line; the three ngspice numbers are unchanged.
- **A regression of 0.2.0, found and fixed on 2026-12-30.** When the PDK helpers began to
  return the placed pins, `sky130.npn` got its `return` in front of the line that labels the
  substrate pin, so 0.2.0 and 0.2.1 left that pin open in any sheet drawn by coordinates with
  the helper (`verify` failed it as an auto-named net; the placer does not use the helper).
  It showed when `dabg_gm1` was regenerated and was no longer the stored file. Two tests now
  hold it: the helper writes the label, and the `dabg_gm1` generator, which needs neither
  xschem nor symbol files, reproduces `examples/lib/xk/dabg_gm1.sch` byte for byte.
  Not built, suggested by the same session: an `erc` finding for a 0 V source or an ammeter in
  a sheet that has pins; a bench call that writes the probe card, returns the vector name and
  checks the path against the netlist; a guard option that reads a 0 V source as a wire, so
  that taking a meter out of a cell reports as equivalent but for the meters.
- **Five drawing rules from the owner's review of a kit-drawn sheet (2026-12-31, DECISIONS.md
  #18 to #22).** A wire leaves a pin the way its lead points, on every side; no zero is written
  for a current; text defers to the drawing; no four wires meet in one point; a narrow sheet
  has its notes beside it.
  - *Measured on xschem-claude* (`xschem get bbox_selected` of fourteen texts at five zooms):
    text is drawn at 52 units per em per unit of size in the system's sans-serif, so a width is
    the sum of the font's advance widths. With DejaVu Sans read from its own `hmtx` table the
    model is within 0.2 % zoomed in and within about 3 % at one unit per pixel, where advances
    are rounded to pixels. A line is 60.5 per unit of size, and so is the pitch of a multi-line
    text. `hcenter=true` and `vcenter=true` centre a text on its anchor. The kit's earlier
    estimate (40 per character) was about 1.5 times too wide; `geom.text_width` replaces it, and
    the placer now packs the example amplifier 100 units narrower.
  - *Which way a pin's lead points* is read from the symbol (`Symbol.lead`). A rule by the pin's
    place from the origin alone disagrees with the drawn lead on 110 pins of 41 symbols in the
    libraries here: blocks whose side pins sit far from the middle, and blocks whose top and
    bottom pins sit far to the side (the example's switch cell).
  - *Built*: `xsch style` and the `style` step of `verify` (warnings); `Sheet.vh`, `Sheet.hv`;
    `Sheet.notes`, which chooses over or beside the drawing; `Sheet.leg` centred and refusing a
    zero; `currents(NAME=None)` and `Cell(..., static=False)`; in the placer, a label stub on a
    block's top or bottom pin along the lead, and one side of a trunk moved 20 units where
    four wires would meet. The example switch cell's notes stand beside its drawing.
  - *Checked*: on the reviewed sheet as first drawn the check reports exactly the four pins the
    owner rewired, the two junctions and the three notes; everything the kit draws (the four
    examples, the fifteen sheets its tests build, the placer's own `dabg_gm1`) is free of
    findings; the bench's three numbers are unchanged.
  - *Not done*: the bench template does not stagger a four-way junction (none arises in its
    tested shapes; `style` would report one). A generator that refuses to write over a sheet
    edited by hand, and `xsch diff`, stay item 9 of the open work; the review showed the need
    (two of eight sheets edited by hand in one evening). The owner's older sheets carry many
    findings of the new check (on 68 sheets of one library: 178 pins, 176 texts, 5 junctions);
    they are warnings there.

## How the seeding machine verified

```
export XSCHEM=<xschem-claude build>/src/xschem     # plus the PDK selection the sourced rc expects
# rc (.scratch/xschemrc.local): source the sibling project's xschemrc, then append a registry file
#     with   DEFINE xk <kit>/examples/lib/xk   to XSCHEM_LIBRARY_DEFS (colon-separated string)
python3 -m xsch netlist examples/lib/xk/dabg_gm1.sch -o /tmp/out --rcfile .scratch/xschemrc.local
python3 -m xsch overlaps examples/lib/xk/dabg_gm1.sch \
  --lib <devices library root> --lib <sky130 xschem library root> --lib examples/lib
```
`.scratch/` is gitignored; recreate the rc for your machine.

## What must stay out of this repository

The owner's rulings (DECISIONS.md): no files from xschem or its forks (licence), no material
from the sibling project's confidential telescopic-amplifier work (ideas only), no private
simulation-environment conventions, and no cells of the owner's other than the ones released
as examples.
