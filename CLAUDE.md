# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

`xschem-agent-kit`: conventions (`CONVENTIONS.md`), a Python package (`xsch/`, standard library
only; its centre is the placer, `xsch/place.py`, which draws a cell from its netlist and a
one-line floorplan, with `xsch/bench.py` beside it for a testbench from its netlist) and Agent Skills (`skills/`, installed as a Claude Code plugin by
`.claude-plugin/plugin.json`) for drawing xschem schematics that human designers accept, with a
netlist guard that proves a drawing is the circuit. The session working here owns the repository.
`DECISIONS.md` records the owner's rulings; `HANDOFF.md` records what the seeding session did,
what it could not verify, and the open work in the order that pays. Read those three before
changing anything.

## Rules

- **The picture is an input and an output.** Every schematic change is rendered and looked at
  (`python3 -m xsch render`) before it is called done; the checklist at the end of CONVENTIONS.md
  is the definition of done.
- **Equivalence before aesthetics.** A redraw must pass `python3 -m xsch guard old new` with
  EQUIVALENT; instance order is preserved because ngspice's results depend on it.
- **Read geometry, never memorise it.** Pin positions and boxes come from the `.sym` files
  (`python3 -m xsch symbol`, `python3 -m xsch pins`).
- **xschem-claude is the target.** It is the default in every doc, example and check, and no
  other xschem is supported or tested (DECISIONS.md #9). A feature that needs the premium build
  (instance groups, for one) is optional and says so. Probe what a binary can do by trying the
  command, not by version.
- **Nothing is copied from xschem, its forks or other projects' private material.** The kit is
  Apache-2.0 and holds only its own code and text. Ideas are fine; files are not.
- **Headless hygiene.** Throwaway HOME, no inherited DISPLAY, a timeout on every run, the output
  file (deck or PNG) is the verdict, not the exit code.
- **Tests run without xschem.** `python3 -m unittest discover -s tests` must pass before a commit;
  anything that needs a binary is an example or a documented manual check.
- **Commit only when the owner asks.** The repository becomes public when the owner says so.

## Commands

No build step, no linter, no dependencies. Linux and other Unix systems only; native Windows is
not supported (DECISIONS.md #8). `python3` everywhere: not every machine has `python`.

```
python3 -m unittest discover -s tests                                        # all tests
python3 -m unittest tests.test_xsch.NetlistTests.test_guard_accepts_renames  # one test
python3 -m unittest discover -s tests -k guard                               # tests matching a substring
claude plugin validate .                                                     # manifests and skill frontmatter
claude --plugin-dir . plugin details xschem-agent-kit                        # the skills it loads and their token cost
```

The command line is `xsch` for users: `bin/xsch`, which finds the kit from its own location and
which Claude Code puts on the Bash tool's PATH while the plugin is enabled. From the repository
root `python3 -m xsch` is the same thing. User-facing text (README, skills, CONVENTIONS) writes
`xsch`.

| `xsch ...` | needs | exit code |
|---|---|---|
| `init --xschem-claude DIR [--pdk NAME] [--lib NAME=DIR] [--dir D]` | an xschem-claude checkout | error if its binary or the workarea's registry is missing |
| `run GEN.py [ARGS]` | | |
| `verify SCH [--against OLD.spice] [--no-render] [--zoom x1 y1 x2 y2] [--external CELL]` | xschem, `xvfb-run`, `.sym` files | 0 PASS, 1 FAIL, 2 INCOMPLETE |
| `netlist SCH [-o OUTDIR]` | xschem | 1 if the log has `IS MISSING` or `SKIPPING`; error if no deck |
| `guard OLD.spice NEW.spice` | | 0 EQUIVALENT, 1 DIFFERENT |
| `autonets DECK.spice [--subckts]` | | 0 none, 1 found |
| `erc SCH [--deck DECK.spice] [--external CELL]` | `.sym` files | 0 none or warnings only, 1 an error, 2 incomplete |
| `overlaps SCH` | `.sym` files | 0 none, 1 candidates, 2 incomplete |
| `style SCH` | `.sym` files | 0 none, 1 findings, 2 incomplete |
| `groups SCH` | `.sym` files | 0 none or all in order, 1 problems, 2 incomplete |
| `pins SCH [--inst NAME]` | `.sym` files | |
| `symbol LIB/CELL [--raw]` | `.sym` files | 2 not found |
| `render SCH [-o PNG] [--zoom x1 y1 x2 y2] [--size W H] [--display :N] [--annotate [RAW]]` | xschem, `xvfb-run` | error if no PNG, or if RAW is missing or gives no operating point |
| `conventions [HEADING \| --all]` | `CONVENTIONS.md` beside the package | 2 no such section |

- **Settings.** `xsch.ini` in the working directory or a parent (`$XSCH_CONFIG` names one
  directly) gives `xschem`, `rcfile`, `defs`, `lib`, `outdir` and `external` (cells whose empty
  body in the netlist is accepted: a Verilog-A file or a model the simulation supplies);
  `xsch init` writes it together
  with an `xschemrc` and a `library.defs`. An option (`--xschem`, `--rcfile`, `--defs`, `--lib`,
  `-o`, `--external`) wins over the environment (`$XSCHEM`, `$XSCH_LIBS`), which wins over the file. The file
  exists because shell variables do not survive between an agent's tool calls. The rc that
  `init` writes also sets the workarea's model directories (read from the workarea's launch rc,
  `config.workarea_paths`), because the netlist text of a bench's corner block names them; an rc
  written before that needs the line added, or the deck has a `?` where the `.lib` path belongs.
- **Libraries are found twice, from the same registry.** xschem-claude reads `library.defs`
  files through `XSCHEM_LIBRARY_DEFS` in the rc (netlist, render). The kit's own reader reads the
  same files, named by `defs` in `xsch.ini` or by `--defs` (erc, overlaps, groups, pins, symbol,
  verify). `--lib ROOT` is the older way and still works: the directory that contains the
  library directory, or the library itself.
- `erc`, `overlaps`, `style`, `groups` and `verify` print `INCOMPLETE` and exit 2 when a symbol was
  not found, which is no verdict; `pins` names the symbols in a last line.
- A netlist run is clean when the log has no `IS MISSING` and no `SKIPPING` (an unescaped brace
  drops the instance). `netlist` and `verify` read the log.
- `verify` does not fail on overlap candidates; the render judges them. Of the `erc` findings
  an error fails it (a width mismatch, a no-connect of the wrong width, a tap of bits its bus
  lacks, colliding names, an empty sub-cell) and a warning does not (what floats: an open bit,
  a tap that connects nothing); warnings are printed under the `erc` step and counted on the
  last line, `PASS with N warning(s)` (DECISIONS.md #12 to #16). A pin with nothing drawn on it
  still fails, through `autonets`: its net has no name. A `style` finding (a pin whose wire
  does not continue its lead, four wires in one point, a text over the drawing that passes its
  rightmost pin; DECISIONS.md #18 to #22) is a warning too, counted on the same last line.

Verify the example with xschem-claude (`<xc>` is the checkout). `init` writes `examples/xsch.ini`
and `examples/xschemrc`, which are gitignored like `xsch_out/` and `.scratch/`:

```
cd examples && ../bin/xsch init --xschem-claude <xc>
../bin/xsch run dabg_gm1/gen_dabg_gm1.py     # rewrites lib/xk/dabg_gm1.{sch,sym}; byte-identical unless the drawing changed
../bin/xsch verify lib/xk/dabg_gm1.sch       # PASS, 1 overlap candidate, 8 groups; then look at xsch_out/dabg_gm1.png
../bin/xsch run miller_ota/gen_miller_ota.py # the placer's example: rewrites lib/xk/miller_ota.{sch,sym}
../bin/xsch verify lib/xk/miller_ota.sch     # PASS, no overlap candidates, 3 groups
../bin/xsch run tb_miller_ota/gen_tb_miller_ota.py   # the bench template's example: rewrites lib/xk/tb_miller_ota.sch
../bin/xsch verify lib/xk/tb_miller_ota.sch  # PASS, no overlap candidates; 17 device lines
(cd xsch_out && ngspice -b tb_miller_ota.spice)      # v(out) 2.500 V, i(vdut) 51 uA, v_end 2.600 V; writes tb_miller_ota.raw
../bin/xsch render lib/xk/tb_miller_ota.sch --annotate   # xsch_out/tb_miller_ota_op.png: 51.28u at VDUT, -56.28u at VSUP
```

A change to the placer is checked on both: `miller_ota` must still pass and be looked at, and
the placer's own description of `dabg_gm1` (not kept in the repository; write it from
`gen_dabg_gm1.py`'s devices, with `xsw` as a block and the two test sources left out of the
columns) must still be EQUIVALENT to the netlist of `lib/xk/dabg_gm1.sch` under `verify --against`,
with no `style` warning: it is the one drawing here that has a block's top and bottom pins and a
port on a leg whose trunk leaves the other way.
A change to the bench template is checked on `tb_miller_ota`: PASS, looked at, and the three
ngspice numbers above. Its other shapes (series and feedback elements, a differential bench)
are only in the unit tests, on fake symbols, so a change to how they are drawn is also rendered
once with real symbols.

## Architecture

`xsch/__main__.py` parses options, resolves the settings (option, environment, `xsch.ini`) and
prints; the logic is in the modules, which build on each other in this order.

- **`schfile.py` has two halves that do not share a model.** The reader (`parse`) returns `Rec`s
  in file order, each keeping its raw fields and which of them were brace blocks, so
  `dumps(parse(text)) == text` for a file as xschem writes it. Record kinds outside `_NFIELDS`
  and `P` are skipped, so the round trip holds only for those. Attribute values come back as
  the file has them, braces still escaped (`\{vos\}`); only `Rec.text` unescapes. The writer
  (`Sheet`) is an append-only list of record strings: call order is file order is netlist order,
  and nothing can be moved afterwards, so a redraw's generator places instances in the old
  cell's order. `Sheet.inst` and `Sheet.text` escape braces; `Sheet.raw` and the `body` records
  of `write_sym` do not. `Sheet.group` is the one call that rewrites earlier records: it adds
  `xgroups` to its members in place and moves nothing. `Sheet.inst` returns the instance's
  placed pins (`Pins`, read through a `SymbolCache` made from the settings on first use, empty
  when the symbol is not found), so a generator wires to `pins["D"]`; `Sheet.bus`, `Sheet.tap`
  and `Sheet.noconn` write a bus wire, a bus tap and a no-connect as wide as its net.
  `Sheet.vh` and `Sheet.hv` are the two-leg wires that leave a pin along its lead; `Sheet.leg`
  writes a leg's current centred (`hcenter=true`) and refuses a zero; `Sheet.notes` puts title
  and notes over the drawing, wrapped at its rightmost pin, or beside a narrow drawing: it
  compares the scale at which a 16:9 screen shows each page and leaves the usual place only
  for a quarter more (`NOTES_BESIDE`, `NOTE_COLUMN`). The `xgroups` grammar (`GROUP_NAME`,
  `GROUP_OWN_KEYS`, parse and format) is here because the writer needs it. `Sheet.gnd` writes
  `lab=` on every ground symbol: xschem does not take the symbol's default, and a ground
  without it netlists as an auto-named global net.
- **`geom.py` turns `.sym` files into coordinates.** A pin is the centre of a layer-5 `B` box.
  `load_symbol` undoes the brace-block backslash level of the `K` block before reading it, so a
  template whose defaults are quoted expressions (sky130's `ad=\\"expr(...)\\"`) is read whole.
  `rotate` is xschem's ROTATION macro (flip mirrors x first, then rot); the tests pin its
  values, and every pin, box and text position goes through it. `Symbol.lead` says which way
  a pin's lead points, read from the drawing (the straight line that ends on the pin, else the
  box edge it stands on, else its place from the origin), and `Placed.lead` turns it with the
  instance. `resolve_symbol` tries the flat
  layout, then the nested one (the layout of xschem-claude's own libraries). `Placed` joins an instance record with its
  symbol and gives absolute pins, the body box, and the boxes of the symbol's texts with `@attr`
  filled from the symbol's template overlaid by the instance's attributes. Text extents are an
  estimate (`text_width`, `wrap`, `text_bbox`): 52 units per em per unit of size and the
  advance widths of DejaVu Sans, as measured on xschem-claude (HANDOFF.md), built in so that
  a generator's output does not depend on the machine's font. `hcenter` and `vcenter` are read.
- **`netlist.py` holds the runner, the deck reader and the guard.** The runner deletes a stale
  deck before the run and judges by the deck existing afterwards. `parse_element` separates
  nets from model by the element's first letter (X M Q J Z: nets then a model; E G: four nets;
  D and everything else: two); an element of another shape needs a case there, or the guard maps
  the wrong tokens as nets. `compare` walks both decks in order and fills a forward and a
  reverse net map, which is what catches a short or an open as a mapping conflict; each
  subcircuit body gets its own maps, port lists are compared literally, and all comparisons
  ignore case. The lines of a `.control` block are kept with the directives: a bench's simulator
  commands are not elements. `read_deck` also keeps the nets xschem marks as under a no-connect
  (`* noconn NET` comment lines); `auto_nets` leaves those out and takes `netN_K`, a bit of an
  unnamed bus, as auto-named like `netN`.
- **`check.py` composes the two.** `auto_named_nets` reads a `Deck`; `overlaps` reads `Rec`s and
  a `SymbolCache`. Which pairs count is decided in `overlaps()`: never wire against wire or
  body, never an instance's text against its own body, a wire against a text only when it
  passes through the box. `style()` holds the drawing rules a netlist cannot show, and what
  they leave alone is decided there: a wire passing straight over a pin, a strap to the
  device's own pin, a label or port symbol's pin (`NOT_A_LEAD`), a text centred on a point of
  the drawing, a text wholly beside the drawing, and a text within 2 % of its width of the
  edge.
- **`groups.py` reads and checks instance groups** (matched devices whose named properties stay
  identical; enforced by the premium build, kept and ignored by xschem-claude). It reports what
  the premium build reports for a file (`xschem groups check` and `unread` there: differing
  values, one member, mixed symbols, different lists, unreadable entries) and adds the device
  test, which the premium build makes only when its own commands create a group. `NOT_DEVICE`
  is a deny-list because every PDK names its own device types. A member without the attribute
  takes the symbol's template default, so values need the `.sym`.
- **`connect.py` reads the connectivity a sheet draws, without xschem**: wires join where an end
  of one lies on the other (a crossing does not), a pin joins every wire it lies on, labels and
  port pins name nets and one name is one net. It agrees with xschem's netlist on all 62 device
  pins of `dabg_gm1`. `differences` compares a drawing with a description and names each net
  that is shorted, open, unnamed or misnamed.
- **`bus.py` is bus notation as xschem-claude expands it** (`xschem expandlabel`): `expand`,
  `width`, `base` and `compress`, the way back for reports. The colon form keeps the brackets,
  the two-dot form drops them, a count repeats; what does not parse is one bit of that name.
- **`erc.py` counts connections per bit.** `read` makes one `Level` from a sheet with
  `connect`'s wire rules: nets from labels and ports, taps resolved to the slice they name (a
  tap is a connector, neither end counts), a pin bit of bussed element k on net bit
  `(k*W + j) mod` the net's width, and two kinds of quiet connection that count but are never
  reported: a net the symbol's format takes from an attribute (a FET's `body=VDD`) and a net an
  expression reads (`v(INP)`). `check` walks the sub-cells that have a schematic and, given
  the deck, lets the deck's count decide for a named net, in both directions. It returns
  `Finding`s, errors first: a `str` with `.warning`, so the class survives the sub-cell prefix
  and a new rule chooses its class where it is written (a plain line in `Level.items` is an
  error, an `Open` or a `Finding(text, True)` a warning). A level with an
  element letter outside `SURE_KINDS` is not compared with the deck, and a level with a symbol
  not found gives no findings. An empty `.subckt` is a finding unless the cell is `external`. Every bus rule in it
  was measured on xschem-claude (HANDOFF.md), so a change there is measured again, not argued.
- **`place.py` is the placer** (`Cell`). The description is devices with their nets, in netlist
  order, and `columns()`. One drawing is made in this order, and each step only uses the ones
  before it: rows (`_rows`: p-type devices hang from the upper rail, the rest stand on the lower
  one, each a row beyond the device its lead lands on; the order written in a column decides
  where connections leave a choice), gate sides (pair outward, a two-device mirror facing on a
  bus, else left, or right in a `~` column), the plan (`_draw`: per net one trunk in the
  channel most terminals reach, `_reach`; a `bias()` net wires only what stands in one column),
  column positions from estimated text boxes (`_orient_x`), tracks and row heights (`_tracks`:
  trunks fed from the row above get the upper tracks, from below the lower ones, which is what
  keeps two drops in one column apart), and the sheet (`_emit`). `_emit` adds wires net by net
  through `Canvas.fits` (shared with the bench template), which refuses a segment that would
  touch another net's wire or pin or cross a block; a refused trunk keeps the part in one column and labels the rest.
  Where a lead from above and one from below meet a trunk that goes on to both sides, the side
  with fewer terminals runs 20 units beside the track and joins the same vertical line
  (`_trunk_shapes`), so that no four wires meet in one point; the plain trunk is the fallback.
  A label stub on a block's top or bottom pin runs along the lead (`_upright`). `build` then reads
  the sheet back with `connect` and redraws with labels any net that differs, so a wrong
  drawing cannot be returned, only a labelled one. Two-lead devices left out of the columns
  are drawn lying down: in series with one gate (`_series`, `Dev.host`) or as a chain between
  two nets on three or more tracks of its own (`Link`). Every label has a reason in
  `by_label`, which the report prints. Not done: benches, wires to a block's pins, a body pin
  tied by wire to a net that is not its lead's.
- **`bench.py` is the bench template** (`Bench`, a `Cell` whose description half, `build` loop
  and self-check it keeps). The DUT stands at the origin as its symbol is drawn, and each
  two-lead element gets a zone from what it connects, decided in `_classify` in this order, each
  step taking what the ones before left: a meter (alone with a top pin), a bias source under a
  bottom pin (alone there, to ground, with room), the supply row (between ground and the nets
  the top and bottom pins need, grown by one element for a filter) and the bias row (a bottom
  net's source to ground), loops (a right pin's net to a left pin's, one net or a chain), then
  per line of a left or right pin: columns standing under it (stacks down to ground), one
  element lying in series per stretch, columns of two lines joined on a shared net (`Join`),
  and an element from the supply to a left pin's net, which joins the supply row and feeds the
  line from below (`feeds`); the rest stands aside. `_draw` places from the DUT outward, the lowest pin's columns first, so
  no line crosses another's drops, and orders tracks by pin position, so wires from the supply
  and bias rows nest. `_emit` draws through the same `Canvas` as the placer (bodies and
  already placed names are obstacles), puts a ground symbol or a label on every lead no wire
  reached, and names each wired piece of a net once at the longest free run. Title and notes
  stay over the drawing (`where="above"`): the simulator blocks stand at its right. A name beside a
  meter's wire is placed before the long wires, which is why a neighbouring pin can end up by
  label. Not done: a series element in the supply other than the meter, an element between two
  pins of one side, devices with more than two leads.
- **`config.py` holds what a project is.** `load` reads the nearest `xsch.ini`; `read_defs` reads
  xschem-claude's `library.defs` grammar (`DEFINE <name> <path>`, last one wins, paths relative to
  the file) into the name-to-directory map that `geom.resolve_symbol` tries first. `init_project`
  is the one place that knows a checkout's layout (`src/xschem`, `<pdk>/xschem_libs/library.defs`,
  and through `workarea_paths` the `set ::NAME [file join $_ws ...]` lines of `<pdk>/cadence_style_rc`).
- **`verify.py` runs every check and writes the short report** the skills quote (netlist,
  autonets, guard, erc, overlaps, style, groups, render): one line per
  step, details only under a step that found something, a last line `PASS` (with the number of
  `erc` and `style` warnings, if any), `FAIL: <steps>` or
  nothing but the `INCOMPLETE` line. It exists to cost an agent one call and a few hundred
  characters; keep it that short.
- **`render.py`** runs xschem under `xvfb-run` with a Tcl `--command` script (load, zoom, print png).
  With `annotate` it first loads a raw file's operating point (`xschem annotate_op`) and sets
  `annot_show`, which is off in a headless run: without it the values are read and not drawn.
  `xschem raw loaded` below 0 after the load means the file gave no operating point; the script
  then leaves a marker file and prints nothing, and `render` raises. A bench's raw file is
  beside its deck because the simulator is run there, as xschem's own Simulate does, so the
  `write` line of a bench names no directory.
- **`pdk/<name>.py`** are thin functions that append one instance with the PDK's attribute set
  to a `Sheet`, plus `KINDS` and `device()` for the placer: the kinds a `Cell.devices()` line
  may name, and for each the symbol, `{pin: net}`, attributes, the two pins of the current
  path, the gate, and whether it hangs from the upper rail; `CORNER` names the model-corner
  symbol that `Bench.corner()` places. The pin offsets in the docstrings
  are for orientation; code reads the `.sym`. A new PDK is a new module shaped like `sky130.py`.

## What changes together

- The CLI and the writer API are quoted in `README.md`, the four `skills/*/SKILL.md`,
  `CONVENTIONS.md` (the checklist, `Sheet.leg`) and the docstrings of `xsch/__init__.py` and
  `xsch/__main__.py`. A changed command or signature is changed in all of them.
- The placer's calls and what it decides are quoted in the docstring of `xsch/place.py`,
  `skills/xschem-draw-cell/SKILL.md`, `README.md` (*Use*) and `examples/README.md`; the kinds of
  a device line in `xsch/pdk/sky130.py` (`KINDS`) and that skill. The wording of its report
  and of `PlaceError` is asserted in the tests.
- The bench template's calls and zones are quoted in the docstring of `xsch/bench.py`,
  `skills/xschem-draw-bench/SKILL.md`, `README.md` (*Use*) and `examples/README.md`. The wording
  of its report and of its errors is asserted in the tests.
- The connectivity rules, the class of each finding (error or warning) and its wording are stated in the docstring of
  `xsch/erc.py`, *Buses* in `CONVENTIONS.md` (and a line of its checklist), the README's
  *Connectivity and buses* and `skills/xschem-verify/SKILL.md` (*What erc reports*); the wording
  is asserted in the tests. The writer's bus calls are quoted in `skills/xschem-draw-cell/SKILL.md`
  and that README section.
- What a design cell may hold for simulation (DECISIONS.md #17: nothing that measures, a loop
  break is a PDK metal resistor, an offset source is permitted, a bench may hold anything) is
  stated in `CONVENTIONS.md` (*Device conventions*, the bench's meter bullet, the checklist) and
  in the draw-cell, draw-bench and groups skills.
- The drawing rules of DECISIONS.md #18 to #22 (a pin left along its lead, no zero current, text
  that defers to the drawing, no four wires in one point, a narrow sheet's notes beside it) are
  stated in `CONVENTIONS.md` (*Sheet layout*, *Leg currents on the sheet*, *Wires versus labels*,
  the checklist), the docstrings of `check.style` and `Sheet.notes`, the README's *Drawing
  style* and the draw-cell and verify skills; the wording of each `style` line, of the placer's
  `legs without a current` remark and of the zero refusal is asserted in the tests.
- What a group is, and what is refused, is stated in `Sheet.group`, `xsch/groups.py`,
  `skills/xschem-groups/SKILL.md` and the README's *Instance groups*. `GROUP_OWN_KEYS` follows the
  premium build's `xschem groups excluded`.
- The plugin is the repository root: `.claude-plugin/plugin.json` and `marketplace.json` (its
  plugin entry's name must equal the manifest's), `skills/`, and `bin/xsch`. Skill descriptions
  are loaded into every session of every user (about 550 tokens in all); after touching a
  skill, read the cost from `claude --plugin-dir . plugin details xschem-agent-kit`. The wording
  of the `verify` report is quoted in `skills/xschem-verify/SKILL.md` and asserted in the tests.
- The version is in `pyproject.toml`, `xsch/__init__.py` and `.claude-plugin/plugin.json`. Raise it
  with every push that users should receive: `claude plugin update` compares the number and
  keeps the installed copy when it has not changed, whatever the repository holds.
- `examples/lib/xk/dabg_gm1.{sch,sym}`, `miller_ota.{sch,sym}` and `tb_miller_ota.sch` are
  generator output (a unit test regenerates `dabg_gm1.sch` and compares it byte for byte, so a
  change to its drawing, to the writer or to a PDK helper it uses shows there; the other two
  need symbol files and are regenerated by hand); `dabg_sw4.{sch,sym}` is not generated (its
  title and note were placed beside the drawing with `Sheet.notes` on 2026-12-31, by script). `examples/miller_ota/miller_ota.png`
  and `examples/tb_miller_ota/tb_miller_ota.png` are those sheets' renders: replace one when its
  template changes the drawing. `examples/tb_miller_ota/tb_miller_ota_op.png` is the bench with
  its operating point: after the simulation, the bench's render command with `--annotate -o`. The bench's is rendered with its own frame (`xsch render
  lib/xk/tb_miller_ota.sch --zoom -630 -395 1090 335 --size 2560 1086`): xschem's whole-sheet frame
  cuts the end of the longest line of the simulator block, so the PNG that `verify` writes is not
  the stored one. The bench instantiates `xk/miller_ota`, so a changed symbol of
  that cell means regenerating the bench too. `examples/xschemrc.example` repeats by hand what
  `init` writes, the model directory included. The example's render is stored twice, as `examples/dabg_gm1/dabg_gm1.png` and
  `docs/img/dabg_gm1_sky130.png` (the one CONVENTIONS.md shows); replace both.
  `examples/dabg_gm1/guard_output.txt` is the guard's output against the hand-placed original.
  That cell is the owner's and is not in the repository, so the file is re-recorded only on a
  machine that has it, and after any change to the guard's report text.
