# Decisions

Rulings by the repository owner that shaped this kit (2026-12-19; #12 to #15 were given while a
trimmed reference with a trim bus was drawn with the kit, and confirmed on 2026-12-29).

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
| 12 | floating pins | always reported, outputs included: an output that drives nothing is a finding like an input that is not driven. A bit is left open only by a no-connect placed on it |
| 13 | bus widths | a pin whose width is not its net's is an error, as it is in Cadence |
| 14 | a no-connect on a bus | one bussed no-connect covers the bus when its width is the bus's; one of another width is a finding |
| 15 | a set of like signals | is a bus: a trim word is one pin `T[4:0]` and one bus wire, not pins `T0`, `T1`, ... |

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
- **Text extents are estimates.** No xschem command returns one text's extent; the vector font's
  advance is used and the render is the judge.
- **Headless hygiene.** Every xschem run gets a throwaway HOME and no inherited DISPLAY; the exit
  code is not the verdict (the deck or PNG must exist); every run has a timeout.

Design decisions taken with the connectivity check (2026-12-29), by the owner session:

- **Connections are counted per bit, on the sheet and in the deck.** The sheet is read without
  xschem, so a finding names the instance, the pin and the bits; the deck xschem wrote then has
  the last word on a named net. A floating bit cannot pass, and a connection the reading cannot
  see (a net taken from an attribute, a net an expression reads) cannot fail a sheet.
- **Bus semantics are measured on xschem-claude, not assumed**: label expansion, a tap's net
  name, the bit a bussed instance's pin takes. HANDOFF.md records what was measured.
- **An empty body fails until the project accepts the cell.** A cell whose body is a Verilog-A
  file netlists as an empty `.subckt`, which is also what a forgotten schematic looks like. The
  report says which of the two it found, and `external = <cell>` in `xsch.ini` accepts the cell.
