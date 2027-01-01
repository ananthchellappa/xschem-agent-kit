"""xsch: write, read, verify and render xschem schematics from Python.

Modules
  place    Cell: a cell described as devices, nets and columns, placed, wired and checked
  bench    Bench: a testbench described as its netlist, drawn around the DUT and checked
  connect  the connectivity a sheet's wires and labels draw, read without xschem
  erc      connectivity per bit: errors (pin and net widths, names) and warnings (what floats)
  bus      bus notation (T[7:0], 5*VSS, R[3:0]) expanded as xschem-claude expands it
  schfile  parse .sch/.sym text; Sheet (schematic writer: inst, vh, bus, tap, noconn, notes, leg, group); write_sym
  geom     symbol geometry: pin positions, pin leads and bounding boxes of placed instances, text widths
  netlist  run xschem headless, read a SPICE deck, the equivalence guard, auto-named nets
  check    checks on a sheet: auto-named nets, overlaps (estimated), drawing style
  groups   instance groups (matched devices whose properties stay identical): read and check
  render   render a sheet to PNG under Xvfb
  pdk      device helpers per PDK (sky130 today)
"""
__version__ = "0.2.3"
