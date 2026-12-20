#!/usr/bin/env python3
"""Example: miller_ota, a two-stage Miller-compensated OTA (sky130A, 5 V devices), described to
the template placer (xsch.place) instead of drawn by coordinates.

    cd examples && ../bin/xsch run miller_ota/gen_miller_ota.py

Writes lib/xk/miller_ota.sch and .sym. The description is the netlist, one line per device in
netlist order, and one line of floorplan: the columns left to right. The placer finds the rows,
turns the pair's gates outward and the load mirror's toward each other, draws each net as one
trunk, lays Rz and Cc (left out of the columns) on a line from the first-stage output to OUT,
and checks that the drawing is the circuit described. Symbols are found through xsch.ini, so
run it where `xsch init` was run (examples/).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
from xsch.place import Cell  # noqa: E402
from xsch.pdk import sky130  # noqa: E402

c = Cell("miller_ota", sky130)
c.title("miller_ota: two-stage Miller-compensated OTA, sky130A 5 V devices")
c.note("First stage: pair M1/M2 2 x 4/1 on the tail MN1, load mirror MP1/MP2. Second stage: MP3 on its sink MN2.")
c.note("Rz and Cc lie on the line from the first-stage output o1 to OUT. Bias: IB into the diode MN0, 1 : 2 : 8.")
c.note("Sizes are illustrative, not a design: the mirrors' W = 2 um (above 1.5 x W_min) stands for a headroom choice.")
c.ports(inp="INP INN IB", out="OUT")
c.devices("""
    MP1 p   d1   d1  VDD   W=2 L=1
    MP2 p   o1   d1  VDD   W=2 L=1
    M1  n   d1   INN tail  W=4 L=1 mult=2
    M2  n   o1   INP tail  W=4 L=1 mult=2
    MN1 n   tail IB  VSS   W=2 L=2 mult=2
    MP3 p   OUT  o1  VDD   W=2 L=1 mult=8
    MN2 n   OUT  IB  VSS   W=2 L=2 mult=8
    MN0 n   IB   IB  VSS   W=2 L=2
    Rz  res o1   nz        L=4
    Cc  cap nz   OUT       W=20 L=20
""")
c.columns("MN0 | MP1 M1 | MN1 | MP2 M2 | MP3 MN2")      # Rz and Cc have no column: they lie between o1 and OUT
c.bias("IB")                                             # a bias mirror spread along the rail: one label per gate
c.currents(MP1="5 uA", MP2="5 uA", MP3="40 uA", MN0="5 uA", MN1="10 uA (tail)", MN2="40 uA")
c.group("pair_in", "M1 M2", "W L nf mult")               # one device split in two: every size, the count included
c.group("mirror_load", "MP1 MP2", "W L nf")              # mirrors: the unit is forced, mult sets the ratio
c.group("mirror_bias", "MN0 MN1 MN2", "W L nf")
print(c.write(os.path.join(HERE, "..", "lib", "xk"), symbol=True))
