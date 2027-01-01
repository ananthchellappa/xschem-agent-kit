---
name: xschem-groups
description: Declare and check instance groups (xgroups) on an xschem schematic - matched devices such as current mirrors, input pairs, cascodes and matched resistors whose sizes must stay identical. Use when asked to group or mark matched devices, or when drawing a cell whose mirrors and pairs should be protected from one-sided edits.
---

# Instance groups: say which devices are one matched device

A group is two or more instances of one device symbol on one sheet whose chosen properties must
stay identical. It is stored on its members: `xgroups=<group>:<prop>,<prop>` in each member's
attributes. An instance in two groups carries both entries in one quoted value.

**Which build does what.** The premium build of xschem enforces a group: an edit that changes a
forced property on some members only is refused, and layout tools can read which devices belong
together. xschem-claude enforces nothing; it keeps the attribute through load and save and
writes the same netlist as without it. A sheet drawn with the kit can therefore always carry
its groups.

## 1. Decide what is matched

A group is a claim about intent: these devices are one device, split. Make it only from
connectivity you can state.

| kind | what the netlist shows | force | leave free |
|---|---|---|---|
| current mirror, mirror bank | one symbol; gates on one net, sources on one net, bulks on one net; one device diode-connected (in a wide-swing mirror its gate is on the drain of the cascode above it) | the unit size: `W L nf` | the count (`mult`, `m`), which sets the ratio |
| mirror with its ratio in `W` | as a mirror, but the legs' `W` differ at equal count (a 3/6 diode feeding 6/6 outputs) | what every leg shares: `L nf` | `W` and the count; say the ratio is in `W` |
| mirror legs, reference elsewhere | one symbol; gates on one net that is a pin of the sheet; sources on one net; none diode-connected; unit sizes agree | as a mirror; say the reference is on another sheet | the count |
| degenerated mirror | a mirror with one resistor between each source and the common node | the devices as a mirror; the resistors, if one symbol and equal, as a group of their own | |
| two halves of one path in a bank | two mirror outputs that feed the two sides of a differential path (the sources on a folded cascode's fold nodes) | a second group of just those two, as a pair | nothing |
| active load | a mirror whose two drains are the two drains of a pair | as a mirror | the count |
| cascodes of a mirror | one symbol; gates on one net; each source on the drain of a different mirror device | `W L nf` | the count |
| input pair | exactly two; sources on one net (the tail: an internal node, never a rail); gates on two nets; drains on two nets | `W L nf` and the count | nothing |
| degenerated pair | a pair whose sources (emitters) each reach the tail through an equal resistor | the devices as a pair; the two resistors as a group of their own, count included | |
| follower pair | two; drains on one net, a supply; gates on two nets; sources each on its own load, or tied on one sense node | as a pair | nothing |
| cross-coupled pair | two; sources on one net; each gate on the other's drain | as a pair | nothing |
| cascodes of a pair | one symbol; gates on one net; sources on the pair's two drains or on the two fold nodes | as a pair | nothing |
| matched resistors, capacitors | one symbol; a string end to end, two loads from one net, or a ratioed network of units | the unit size (`L`, and `W` where the symbol has one) | the count where it sets a ratio |
| bipolar mirror or pair | as the MOS kind, with collector, base and emitter | the emitter size (on sky130 it is `model`) | `m` where it sets a ratio |

Separate jobs get separate groups: never a cascode with the device under it, never a pair
device with its load. An instance may be in two groups (a mirror leg that is also half of a
path).

**Test sources do not hide a shape.** Designers leave sources in a cell: an offset source
between two gates that are otherwise one net, a 0 V source as an ammeter in a branch. For
recognition, read as a wire a two-pin voltage source of 0 V that has neither side on ground,
and one of any value with a gate (base) of the same symbol on each side; then apply the table.
Confirm it is a test source (zero in normal use), never make it a member, and tell the
designer the group was found through it. An offset source is permitted in a cell; a meter is
not: never draw one, and on a redraw keep the one that is there and report it.

Property names are the symbol's own, case included: sky130 `W L nf mult`, IHP SG13G2
`w l ng m`, GF180 `W L nf m`, the generic `devices` FETs `w l m`. Read them from the symbol:
`xsch symbol LIB/CELL` prints its template.

This is the grouping side of *Matched devices and ratios* in `CONVENTIONS.md`: matched devices
are multiples of one unit device, so a group forces the unit and leaves the multiple free.

**Do not group** a device of the right symbol in the wrong place (a gain device beside a
mirror, its gate on another net); switches and transmission gates (switches on one enable or
clock pin look exactly like mirror legs whose reference is elsewhere: read the pin's name and
what drives it); two common-source stages on a rail; devices biased from different nets;
dummies; logic built from FETs; pins, labels, probes, sources and code blocks; or subcircuit
instances. Do not force `model` on a PDK FET (the symbol fixes it) nor, unasked, `body` on a
three-pin symbol. A group never crosses hierarchy: group the devices inside the
subcircuit's own schematic.

**Ask the designer, and group nothing for that candidate meanwhile, when**
- a property you would force differs between the candidates (a slip, a deliberate ratio, or
  devices that are not matched at all); this includes degeneration resistors that differ;
- devices share a gate net with no reference on the sheet, and the net is not a pin, or their
  unit sizes differ, or the pin may be an enable or a clock;
- a pair's tail would be a rail, one tail holds four or more devices, or the tail is a resistor
  you are not sure of;
- bipolars sit at a ratio in a bandgap core (bases and collectors on one net, `m` 1 and 8):
  matched units, but ask before grouping them;
- the sheet already has groups that disagree with what you found.

Never change a value to make a group fit, and never rename or remove a designer's groups
unasked.

## 2. Write the groups

```python
pdk.fet(s, "MP3", "p", 300, -500, 10, 1, "VDD")
pdk.fet(s, "MP4", "p", 1300, -500, 10, 1, "VDD", flip=1)
s.group("casc_p", ["MP3", "MP4"], "W L nf mult")      # after the members are placed
```

`Sheet.group` writes the same entry on every member and moves no record, so instance order and
the netlist stay as they were. It raises `ValueError` where it can see the group is wrong:
fewer than two members, two symbols, a bad or repeated name, a property that is xschem's own
(`name`, `spice_ignore`, ...), or values that differ **as text** (`2` and `2.0` differ, and so
do `1u` and `1e-6`).

Names say kind, then role: `mirror_bias`, `pair_in`, `casc_load`, `rstring_fb`. Letters,
digits, `_` and `-`; no `.`. Names such as `pair1`, `mirror1` or `group1` on a sheet were given
in the GUI and are the designer's.

Drawing from a description, you know the roles already: declare each group where you place its
row. Redrawing an existing cell, apply the table to its netlist and keep the groups it has.

## 3. Check

```
xsch groups lib/cell.sch                    # every group: ok   (xsch verify runs it too)
xsch guard before.spice after.spice         # EQUIVALENT: a group changes no netlist line
```

`groups` lists each group with its members and forced properties and reports: one member only,
a member of another symbol, members that carry different lists, a forced value that differs (a
member without the attribute takes the symbol's template default), a symbol that is not a
device, an entry no build can read. Exit 0 when all is in order, 1 on a problem, 2 with
`INCOMPLETE` when a member's symbol was not found (fix `defs` in `xsch.ini`). It needs no xschem,
and it is the only check of whether the members are devices: the premium build tests that when
its own commands make a group, not when it reads one from a file.

With the premium build, a second check is to open the sheet there and ask:

```tcl
xschem groups check      ;# empty when nothing needs attention
xschem groups unread     ;# empty when every entry was read
xschem groups list       ;# each group: members, forced properties, status
```

## 4. Tell the designer

For each group: its name, members, forced properties and what was left free (the ratios);
which groups were found through a test source, and which mirrors have their reference on
another sheet; and each candidate you asked about instead of grouping.
