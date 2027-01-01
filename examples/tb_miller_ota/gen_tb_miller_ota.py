#!/usr/bin/env python3
"""Example: tb_miller_ota, the Miller OTA of ../miller_ota as a unity-gain buffer, described
to the bench template (xsch.bench) instead of drawn by coordinates.

    cd examples && ../bin/xsch run tb_miller_ota/gen_tb_miller_ota.py
    ../bin/xsch verify lib/xk/tb_miller_ota.sch
    (cd xsch_out && ngspice -b tb_miller_ota.spice)   # the simulator runs beside the deck
    ../bin/xsch render lib/xk/tb_miller_ota.sch --annotate    # the operating point on the sheet

Writes lib/xk/tb_miller_ota.sch. The description is the bench's netlist: the DUT with the net on
each pin, then the elements in netlist order. The template puts each element where the bench
rules of CONVENTIONS.md want it (the supplies in a row at the left under the supply wire, the
0 V meter on the DUT's supply pin, the stimulus at the left, the load at the right, the feedback
as a wire loop around the bottom), names every net once and checks that the drawing is the
circuit described. Symbols and the model path are found through xsch.ini and the rc that
`xsch init` wrote, so run it in examples/.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
from xsch.bench import Bench  # noqa: E402
from xsch.pdk import sky130  # noqa: E402

b = Bench("tb_miller_ota", sky130)
b.title("tb_miller_ota: unity-gain buffer; operating point, supply current, 100 mV step")
b.dut("x1", "xk/miller_ota", INN="OUT", VDD="VDD_DUT", VSS="0")     # a pin not named: the net of its own name
b.devices("""
    VSUP  V VDD 0        value={vsup}
    VDUT  V VDD VDD_DUT  value=0 savecurrent=true
    IB    I VDD IB       value={ib}
    VIN   V INP 0        value="pulse({vcm} {vcm+vstep} 1u 1n 1n 1 2)"
    CL    C OUT 0        value={cl}
    ILOAD I OUT 0        value={iload}
""")
b.params(vsup=5, vcm=2.5, vstep=0.1, ib="5u", cl="2p", iload=0)
b.corner("tt")
b.code("SIM", """
.control
save all
op
write tb_miller_ota.raw
print v(out) v(inp) i(vdut)
tran 2n 3u
meas tran v_end find v(out) at=2.9u
meas tran t_rise trig v(out) val=2.51 rise=1 targ v(out) val=2.59 rise=1
.endc
""")
print(b.write(os.path.join(HERE, "..", "lib", "xk")))
