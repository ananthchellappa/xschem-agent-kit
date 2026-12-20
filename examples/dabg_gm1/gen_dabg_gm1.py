#!/usr/bin/env python3
"""Example: dabg_gm1, an npn-input folded cascode with dynamic element matching of its PMOS
current sources (sky130A, 5 V devices), drawn with xsch to the conventions in CONVENTIONS.md.

    python3 gen_dabg_gm1.py [--lib ../lib/xk] [--layout flat|nested]

Writes <lib>/dabg_gm1.sch and <lib>/dabg_gm1.sym (flat layout). The sub-cell
dabg_sw4 (a four-switch cross-bar) is in the same library. The sheet references the
sky130_fd_pr symbols, so the library registry must offer that library and this one when
netlisting or rendering (examples/xschemrc.example).

Sheet layout: VDD rail at y -700, VSS rail at y +140; the two half circuits are columns at
x 300 (side A: MP1 / MP3 / MN3 / Q5) and x 1300 (side B, flipped); the swap switch xsw sits
between the PMOS sources and the fold nodes; the npn pair, emitter resistors and tail are in
the middle; the common-mode followers MN5/MN6 and their tail are at x 1540..1820; the PMOS
sources' own diode MP0/MN0 at x 2340. Every leg carries its typical current on the rail.

The matched sets are declared as instance groups (xgroups on the members; enforced by the premium
build of xschem, kept and ignored by xschem-claude; the netlist is the same with or without them).
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
from xsch.schfile import Sheet, TRIANGLE, cell_paths, write_sym  # noqa: E402
from xsch.pdk import sky130 as pdk  # noqa: E402

SW4 = "xk/dabg_sw4"   # library-qualified reference to the switch sub-cell (library xk)


def build() -> Sheet:
    s = Sheet()
    s.text("dabg_gm1: npn-input folded cascode with dynamic element matching (DEM) of its PMOS current sources. "
           "sky130A 5 V devices, VDD 2.5 .. 3.3 V.", 0, -1000, 0.4)
    s.text("Pair Q1/Q2 npn 1x1 at 1 uA each (tail MN5t 2 uA from VBN), one emitter resistor RE1/RE2 per side; "
           "G_m = 1/(VT/I + RE). Bottom sources Q5/Q6 npn at 1 uA; cascodes MN3/MN4 (VCN) and MP3/MP4 (VCP) 10/1.", 0, -960)
    s.text("MP1/MP2 6/6 (2 uA each, gate vbp2 from their own 3/6 diode MP0 at 1 uA) are the only MOS devices whose mismatch "
           "reaches the input. xsw (dabg_sw4, minimum-width PMOS switches) swaps their drains d1/d2 between the fold nodes fa/fb", 0, -935)
    s.text("at the chopping rate: P1B low = straight (d1-fa, d2-fb), P2B low = crossed. The swap turns the sources' mismatch and 1/f noise "
           "into a zero-mean square wave that the following notch filter removes.", 0, -910)
    s.text("Common-mode feedback: followers MN5/MN6 on OUTN/OUTP share the tail MNcm; their source cmg drives the bases of Q5/Q6, so the "
           "output CM settles at Vbe(Q5) + Vgs(MN5). Test sources: VOSP in series with MP2's gate (the mismatch to be swapped out),", 0, -885)
    s.text("VOSQ in series with Q1's base (dc offset vosq plus a step vstep at tstep, the pulse-injection test of a sampled loop). "
           "INP up -> Q1 current up -> less for MP3 -> OUTN falls.", 0, -860)
    # rails and pins: supplies at the left edge, bias and clocks below them
    s.pin("iopin", 0, -700, "VDD", flip=1)
    s.wire(0, -700, 2460, -700)
    s.pin("iopin", 0, 140, "VSS", flip=1)
    s.wire(0, 140, 2460, 140)
    s.pin("ipin", 0, -520, "P1B")
    s.pin("ipin", 0, -480, "P2B")
    s.pin("ipin", 0, -340, "VCP")
    s.pin("ipin", 0, -160, "VCN")
    s.pin("ipin", 0, -60, "VBN")
    s.wire(0, -60, 60, -60)
    s.lab(60, -60, "VBN", flip=1)
    # the two half circuits: a column each, side B is the mirror image (flip 1)
    for X, side, flip in ((300, "A", 0), (1300, "B", 1)):
        xd = X + (20 if not flip else -20)   # drain / source column
        xg = X - (20 if not flip else -20)   # gate side
        nm = {"A": ("MP1", "MP3", "MN3", "Q5"), "B": ("MP2", "MP4", "MN4", "Q6")}[side]
        pdk.fet(s, nm[0], "p", X, -640, 6, 6, "VDD", flip=flip)
        s.wire(xd, -670, xd, -700)
        pdk.fet(s, nm[1], "p", X, -340, 10, 1, "VDD", flip=flip)
        s.wire(xd, -310, xd, -190)
        pdk.fet(s, nm[2], "n", X, -160, 10, 1, "VSS", flip=flip)
        s.wire(xd, -130, xd, -30)
        pdk.npn(s, nm[3], X, 0, flip=flip)
        s.wire(xd, 30, xd, 140)
        if side == "A":
            s.wire(xg - 40, -640, xg, -640)
            s.lab(xg - 40, -640, "vbp2")
            s.wire(0, -340, xg, -340)
            s.wire(0, -160, xg, -160)
            s.wire(xg, 0, xg - 40, 0)
            s.lab(xg - 40, 0, "cmg")
            s.lab(xd, -80, "sa", wire=True)
        else:
            # VOSP in series with MP2's gate; the node between them is named g2
            s.wire(xg, -640, xg + 40, -640)
            s.lab(xg + 20, -640, "g2", rot=1)
            s.inst("devices/vsource", "VOSP", xg + 70, -640, rot=3, savecurrent="false", value="{vosp}")
            s.wire(xg + 100, -640, xg + 120, -640)
            s.lab(xg + 120, -640, "vbp2", flip=1)
            for y, n in ((-340, "VCP"), (-160, "VCN"), (0, "cmg")):
                s.wire(xg, y, xg + 40, y)
                s.lab(xg + 40, y, n, flip=1)
            s.lab(xd, -80, "sb", wire=True, flip=1)
    # the swap: dabg_sw4 rot 0 at (700,-500); B pins = the PMOS drains, A pins = the fold nodes
    s.inst(SW4, "xsw", 700, -500)
    s.path((320, -610), (320, -590), (570, -590), (570, -560))
    s.lab(440, -590, "d1", wire=True)
    s.path((1280, -610), (1280, -590), (830, -590), (830, -560))
    s.lab(1040, -590, "d2", wire=True)
    s.wire(0, -520, 530, -520)
    s.wire(0, -480, 530, -480)
    s.wire(870, -500, 900, -500)
    s.lab(900, -500, "VDD", flip=1)
    s.wire(570, -440, 570, -400)
    s.wire(320, -400, 620, -400)
    s.wire(320, -400, 320, -370)
    s.lab(440, -400, "fa", wire=True)
    s.wire(830, -440, 830, -400)
    s.wire(830, -400, 1280, -400)
    s.wire(1280, -400, 1280, -370)
    s.lab(1160, -400, "fb", wire=True)
    # outputs at the cascode drains, leaving the columns toward the middle
    s.wire(320, -250, 440, -250)
    s.pin("opin", 440, -250, "OUTN")
    s.wire(1280, -250, 1160, -250)
    s.pin("opin", 1160, -250, "OUTP", flip=1)
    # input pair, gates (bases) outward, collectors straight up to the fold nodes
    pdk.npn(s, "Q1", 600, -100)
    pdk.npn(s, "Q2", 1080, -100, flip=1)
    s.wire(620, -130, 620, -400)
    s.wire(1060, -130, 1060, -400)
    s.pin("ipin", 460, -100, "INP")
    s.wire(460, -100, 490, -100)
    # VOSQ in series with Q1's base; the node between them is named b1
    s.inst("devices/vsource", "VOSQ", 520, -100, rot=1, savecurrent="false",
           value="pwl(0 {vosq} {tstep} {vosq} {tstep+10n} {vosq+vstep})")
    s.wire(550, -100, 580, -100)
    s.lab(565, -100, "b1", rot=1)
    s.pin("ipin", 1180, -100, "INN", flip=1)
    s.wire(1100, -100, 1180, -100)
    # emitter resistors (one unit each) and the tail; the emitter nodes are named e1 / e2
    s.wire(620, -70, 620, -50)
    s.lab(620, -60, "e1", flip=1)
    pdk.res(s, "RE1", 620, -20, 9)
    s.lab(600, -20, "VSS")
    s.wire(1060, -70, 1060, -50)
    s.lab(1060, -60, "e2")
    pdk.res(s, "RE2", 1060, -20, 9)
    s.lab(1040, -20, "VSS")
    s.path((620, 10), (620, 40), (1060, 40), (1060, 10))
    s.lab(720, 40, "tail", wire=True)
    pdk.fet(s, "MN5t", "n", 840, 80, 20, 2, "VSS")
    s.wire(860, 40, 860, 50)
    s.wire(860, 110, 860, 140)
    s.wire(780, 80, 820, 80)
    s.lab(780, 80, "VBN")
    # common-mode feedback: followers on the outputs, shared source cmg, tail MNcm
    pdk.fet(s, "MN5", "n", 1540, -260, 20, 1, "VSS")
    pdk.fet(s, "MN6", "n", 1820, -260, 20, 1, "VSS", flip=1)
    s.wire(1560, -290, 1560, -700)
    s.wire(1800, -290, 1800, -700)
    s.path((1560, -230), (1560, -200), (1800, -200), (1800, -230))
    s.wire(1680, -200, 1680, -30)
    s.lab(1680, -140, "cmg", wire=True)
    pdk.fet(s, "MNcm", "n", 1660, 0, 5, 2, "VSS")
    s.wire(1680, 30, 1680, 140)
    s.wire(1600, 0, 1640, 0)
    s.lab(1600, 0, "VBN")
    s.wire(1480, -260, 1520, -260)
    s.lab(1480, -260, "OUTN")
    s.wire(1840, -260, 1880, -260)
    s.lab(1880, -260, "OUTP", flip=1)
    # the PMOS sources' own diode: MP0 3/6 at 1 uA, sunk by MN0 from VBN (a 1:2 mirror at equal L)
    pdk.fet(s, "MP0", "p", 2340, -640, 3, 6, "VDD")
    s.wire(2360, -670, 2360, -700)
    s.path((2320, -640), (2300, -640), (2300, -580), (2360, -580))
    s.lab(2300, -610, "vbp2")
    s.wire(2360, -610, 2360, -30)
    pdk.fet(s, "MN0", "n", 2340, 0, 10, 2, "VSS")
    s.wire(2280, 0, 2320, 0)
    s.lab(2280, 0, "VBN")
    s.wire(2360, 30, 2360, 140)
    # leg currents on the rails (design values at tt, 27 C)
    for x, t in ((320, "2 uA"), (1280, "2 uA"), (1560, "0.25 uA"), (1800, "0.25 uA"), (2360, "1 uA")):
        s.leg(x, -700, t)
    for x, t in ((320, "1 uA"), (860, "2 uA (tail)"), (1280, "1 uA"), (1680, "0.5 uA")):
        s.leg(x, 140, t, below=True)
    # matched sets, each one device split in two: every size is forced, the count included.
    fet, bjt = "W L nf mult", "model m"        # on sky130 the emitter size is the npn's model
    s.group("pair_in", ["Q1", "Q2"], bjt)               # the input pair
    s.group("rdeg_in", ["RE1", "RE2"], "L mult")        # its emitter resistors
    s.group("src_dem", ["MP1", "MP2"], fet)             # the PMOS sources the switch swaps
    s.group("casc_p", ["MP3", "MP4"], fet)              # PMOS cascodes on the fold nodes
    s.group("casc_n", ["MN3", "MN4"], fet)              # NMOS cascodes
    s.group("src_cm", ["Q5", "Q6"], bjt)                # bottom sources, driven by the CM loop
    s.group("pair_cm", ["MN5", "MN6"], fet)             # the common-mode followers
    # the PMOS sources and their diode are a mirror whose ratio is in W (3/6 feeding 6/6): what
    # every leg shares is forced, W and the count stay free. MP2's gate reaches the gate net
    # through the offset source VOSP, read as a wire. MP1 and MP2 are in two groups.
    s.group("mirror_src", ["MP0", "MP1", "MP2"], "L nf")
    return s


PINS = [("INP", "in", -140, -40, "l"), ("INN", "in", -140, 40, "l"),
        ("OUTP", "out", 140, 40, "r"), ("OUTN", "out", 140, -40, "r"),
        ("P1B", "in", -60, -120, "t"), ("VDD", "inout", 0, -120, "t"), ("P2B", "in", 60, -120, "t"),
        ("VBN", "in", -100, 120, "b"), ("VCN", "in", -60, 120, "b"), ("VCP", "in", -20, 120, "b"),
        ("VSS", "inout", 100, 120, "b")]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lib", default=os.path.join(HERE, "..", "lib", "xk"))
    ap.add_argument("--layout", default="flat", choices=("flat", "nested"))
    a = ap.parse_args()
    sch, sym = cell_paths(os.path.abspath(a.lib), "dabg_gm1", a.layout)
    print("wrote", build().write(sch))
    print("wrote", write_sym(sym, "dabg_gm1", TRIANGLE + ["T {DEM} -40 -8 0 0 0.2 0.2 {}\n"], PINS, 120))


if __name__ == "__main__":
    main()
