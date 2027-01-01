# Examples

## miller_ota (sky130A): a cell described, not drawn

A two-stage Miller-compensated OTA: pair, load mirror, tail, second stage on its sink, Rz and Cc,
bias diode. `miller_ota/gen_miller_ota.py` is the whole description: ten device lines in netlist
order, one line of columns, the leg currents and three instance groups. `xsch.place` did the
rest: rows, orientation, wires, the port pins, the symbol, and the check that the drawing is
the circuit described.

| file | what |
|---|---|
| `miller_ota/gen_miller_ota.py` | the description: `xsch run miller_ota/gen_miller_ota.py` |
| `lib/xk/miller_ota.sch`, `.sym` | what it writes |
| `miller_ota/miller_ota.png` | the render |

What to look for on the render: the load mirror's gates facing on one bus with the diode's L;
the pair's gates outward and the inputs straight into them; one tail node dropping onto the
tail device; the second-stage device above its sink with OUT on that column; Rz and Cc lying on
the line from the first-stage output to OUT; `IB` on a label per gate, with the port on the
diode's short; every leg's current on its rail. The report says `IB (bias)` is the only net by
label.

## tb_miller_ota (sky130A): a testbench described, not drawn

The op-amp above as a unity-gain buffer. `tb_miller_ota/gen_tb_miller_ota.py` is the bench's
netlist: the DUT with the net on each pin, six elements, the parameters, the model corner and
the simulator commands. `xsch.bench` did the rest: which element goes where, the wires, one
name per net, ground symbols, and the check that the drawing is the circuit described.

| file | what |
|---|---|
| `tb_miller_ota/gen_tb_miller_ota.py` | the description: `xsch run tb_miller_ota/gen_tb_miller_ota.py` |
| `lib/xk/tb_miller_ota.sch` | what it writes (a bench has no symbol) |
| `tb_miller_ota/tb_miller_ota.png` | the render, with its own frame: `xsch render lib/xk/tb_miller_ota.sch --zoom -750 -395 1110 335 --size 2560 1006` (the whole-sheet frame cuts the end of the longest simulator line) |
| `tb_miller_ota/tb_miller_ota_op.png` | the same sheet with the operating point on it: after the simulation, the same command with `--annotate` |

What to look for on the render: the DUT in the middle; `VSUP` and `IB` in a row at the left
under the `VDD` wire; the 0 V meter `VDUT` standing on the DUT's supply pin, the wire between
them named `VDD_DUT`; the bias wire `IB` running below to its pin; `VIN` under the `INP` line;
the feedback as one wire from `OUT` around the bottom into `INN`; `CL` and `ILOAD` side by side
on the output; a ground symbol under every lead that goes to ground; the parameters, the corner
and the commands at the right. No net goes by label.

The netlist runs as written: `(cd xsch_out && ngspice -b tb_miller_ota.spice)` after
`xsch verify` prints the operating point (`v(out)` 2.500 V on a 2.5 V input, 51 uA through the
meter) and the 100 mV step (`v_end` 2.600 V). The simulator runs beside the deck, so the
bench's `write tb_miller_ota.raw` leaves the operating point there, and
`xsch render lib/xk/tb_miller_ota.sch --annotate` prints the sheet with it: `51.28u` at the
meter `VDUT`, the DUT's own current, and `-56.28u` at `VSUP`, which also feeds the bias source.

## dabg_gm1 (sky130A): a cell drawn by coordinates

An npn-input folded cascode whose two PMOS current sources are swapped at the chopping rate by a
four-switch cross-bar (`dabg_sw4`), with cascodes, npn bottom sources, a follower-based
common-mode feedback and the sources' own bias diode. 25 element lines.

| file | what |
|---|---|
| `dabg_gm1/gen_dabg_gm1.py` | the generator: `xsch run dabg_gm1/gen_dabg_gm1.py [--lib DIR] [--layout flat\|nested]` |
| `lib/xk/dabg_gm1.sch`, `.sym` | what it writes (flat layout; the symbol is a triangle with a DEM mark) |
| `lib/xk/dabg_sw4.sch`, `.sym` | the switch sub-cell the sheet instantiates as `xk/dabg_sw4` |
| `dabg_gm1/dabg_gm1.png` | the render |
| `dabg_gm1/guard_output.txt` | the guard's verdict against the hand-placed original of the cell |

What the example shows:

- **The rules applied.** VDD rail at y -700 and VSS rail at y +140 as wires from left-edge ports;
  the two half circuits as mirrored columns; the pair's bases outward; every leg's current above
  or below its rail; labels only where a wire cannot go.
- **Every net named.** The original had four auto-named nets: the node between each offset test
  source and the device it drives, and the two emitter nodes. Here they are `g2`, `b1`, `e1`, `e2`.
- **The guard.** Against the original's netlist the verdict is EQUIVALENT with exactly those four
  renames, which is the proof that the redraw changed only names and the picture.
- **The matched sets declared.** Seven instance groups of two devices each, every size forced:
  the input pair (`pair_in`), its emitter resistors (`rdeg_in`), the swapped PMOS sources
  (`src_dem`), the cascodes (`casc_p`, `casc_n`), the bottom sources (`src_cm`) and the
  common-mode followers (`pair_cm`). An eighth, `mirror_src`, holds the PMOS sources with their
  diode: a mirror whose ratio is in `W` (3/6 feeding 6/6), so only `L` and `nf` are forced, and
  the two sources are in two groups. `xsch groups` lists and checks them. The netlist
  and the render are the same with or without them; the premium build of xschem enforces them.
- **The overlap estimate finding something true.** `xsch overlaps` reports the two test
  sources' value texts against the rails (the `pwl(...)` stimulus is long) and the followers'
  model texts nearly touching. A designer would shorten the stimulus text for the drawing.

To run it, set this directory up once and verify (the files `init` writes here are local to
your machine and ignored by git; `library.defs`, which registers `xk`, is kept as it is):

```
cd examples
xsch init --xschem-claude <xschem-claude checkout>     # writes xsch.ini and xschemrc
xsch verify lib/xk/dabg_gm1.sch                        # PASS, 3 overlap candidates, 8 groups
xsch run miller_ota/gen_miller_ota.py                  # rewrites lib/xk/miller_ota.{sch,sym}
xsch verify lib/xk/miller_ota.sch                      # PASS, no overlap candidates, 3 groups
xsch run tb_miller_ota/gen_tb_miller_ota.py            # rewrites lib/xk/tb_miller_ota.sch
xsch verify lib/xk/tb_miller_ota.sch                   # PASS, no overlap candidates
(cd xsch_out && ngspice -b tb_miller_ota.spice)        # the bench runs: operating point and step
xsch render lib/xk/tb_miller_ota.sch --annotate        # xsch_out/tb_miller_ota_op.png: 51.28u at VDUT
```

`xschemrc.example` is the same rc written by hand, for a setup without `xsch.ini`: it takes the
checkout from `$XSCHEM_CLAUDE` or from the binary named by `$XSCHEM`.
