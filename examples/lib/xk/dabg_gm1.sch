v {xschem version=3.4.8RC file_version=1.3}
G {}
K {}
V {}
S {}
F {}
E {}
T {dabg_gm1: npn-input folded cascode with dynamic element matching (DEM) of its PMOS current sources. sky130A 5 V devices, VDD 2.5 .. 3.3 V.} 0 -1000 0 0 0.4 0.4 {}
T {Pair Q1/Q2 npn 1x1 at 1 uA each (tail MN5t 2 uA from VBN), one emitter resistor RE1/RE2 per side; G_m = 1/(VT/I + RE). Bottom sources Q5/Q6 npn at 1 uA; cascodes MN3/MN4 (VCN) and MP3/MP4 (VCP) 10/1.} 0 -960 0 0 0.25 0.25 {}
T {MP1/MP2 6/6 (2 uA each, gate vbp2 from their own 3/6 diode MP0 at 1 uA) are the only MOS devices whose mismatch reaches the input. xsw (dabg_sw4, minimum-width PMOS switches) swaps their drains d1/d2 between the fold nodes fa/fb} 0 -935 0 0 0.25 0.25 {}
T {at the chopping rate: P1B low = straight (d1-fa, d2-fb), P2B low = crossed. The swap turns the sources' mismatch and 1/f noise into a zero-mean square wave that the following notch filter removes.} 0 -910 0 0 0.25 0.25 {}
T {Common-mode feedback: followers MN5/MN6 on OUTN/OUTP share the tail MNcm; their source cmg drives the bases of Q5/Q6, so the output CM settles at Vbe(Q5) + Vgs(MN5). Test sources: VOSP in series with MP2's gate (the mismatch to be swapped out),} 0 -885 0 0 0.25 0.25 {}
T {VOSQ in series with Q1's base (dc offset vosq plus a step vstep at tstep, the pulse-injection test of a sampled loop). INP up -> Q1 current up -> less for MP3 -> OUTN falls.} 0 -860 0 0 0.25 0.25 {}
C {devices/iopin} 0 -700 0 1 {name=p1
lab=VDD}
N 0 -700 2460 -700 {}
C {devices/iopin} 0 140 0 1 {name=p2
lab=VSS}
N 0 140 2460 140 {}
C {devices/ipin} 0 -520 0 0 {name=p3
lab=P1B}
C {devices/ipin} 0 -480 0 0 {name=p4
lab=P2B}
C {devices/ipin} 0 -340 0 0 {name=p5
lab=VCP}
C {devices/ipin} 0 -160 0 0 {name=p6
lab=VCN}
C {devices/ipin} 0 -60 0 0 {name=p7
lab=VBN}
N 0 -60 60 -60 {}
C {devices/lab_pin} 60 -60 0 1 {name=l8
sig_type=std_logic
lab=VBN}
C {sky130_fd_pr/pfet3_g5v0d10v5} 300 -640 0 0 {name=MP1
W=6
L=6
body=VDD
nf=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0
sb=0
sd=0
mult=1
model=pfet_g5v0d10v5
spiceprefix=X
xgroups="src_dem:W,L,nf,mult mirror_src:L,nf"}
N 320 -670 320 -700 {}
C {sky130_fd_pr/pfet3_g5v0d10v5} 300 -340 0 0 {name=MP3
W=10
L=1
body=VDD
nf=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0
sb=0
sd=0
mult=1
model=pfet_g5v0d10v5
spiceprefix=X
xgroups=casc_p:W,L,nf,mult}
N 320 -310 320 -190 {}
C {sky130_fd_pr/nfet3_g5v0d10v5} 300 -160 0 0 {name=MN3
W=10
L=1
body=VSS
nf=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0
sb=0
sd=0
mult=1
model=nfet_g5v0d10v5
spiceprefix=X
xgroups=casc_n:W,L,nf,mult}
N 320 -130 320 -30 {}
C {sky130_fd_pr/npn_05v5} 300 0 0 0 {name=Q5
model=npn_05v5_W1p00L1p00
m=1
spiceprefix=X
xgroups=src_cm:model,m}
C {devices/lab_pin} 320 0 0 1 {name=l9
sig_type=std_logic
lab=VSS}
N 320 30 320 140 {}
N 240 -640 280 -640 {}
C {devices/lab_pin} 240 -640 0 0 {name=l10
sig_type=std_logic
lab=vbp2}
N 0 -340 280 -340 {}
N 0 -160 280 -160 {}
N 280 0 240 0 {}
C {devices/lab_pin} 240 0 0 0 {name=l11
sig_type=std_logic
lab=cmg}
C {devices/lab_wire} 320 -80 0 0 {name=l12
sig_type=std_logic
lab=sa}
C {sky130_fd_pr/pfet3_g5v0d10v5} 1300 -640 0 1 {name=MP2
W=6
L=6
body=VDD
nf=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0
sb=0
sd=0
mult=1
model=pfet_g5v0d10v5
spiceprefix=X
xgroups="src_dem:W,L,nf,mult mirror_src:L,nf"}
N 1280 -670 1280 -700 {}
C {sky130_fd_pr/pfet3_g5v0d10v5} 1300 -340 0 1 {name=MP4
W=10
L=1
body=VDD
nf=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0
sb=0
sd=0
mult=1
model=pfet_g5v0d10v5
spiceprefix=X
xgroups=casc_p:W,L,nf,mult}
N 1280 -310 1280 -190 {}
C {sky130_fd_pr/nfet3_g5v0d10v5} 1300 -160 0 1 {name=MN4
W=10
L=1
body=VSS
nf=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0
sb=0
sd=0
mult=1
model=nfet_g5v0d10v5
spiceprefix=X
xgroups=casc_n:W,L,nf,mult}
N 1280 -130 1280 -30 {}
C {sky130_fd_pr/npn_05v5} 1300 0 0 1 {name=Q6
model=npn_05v5_W1p00L1p00
m=1
spiceprefix=X
xgroups=src_cm:model,m}
C {devices/lab_pin} 1280 0 0 0 {name=l13
sig_type=std_logic
lab=VSS}
N 1280 30 1280 140 {}
N 1320 -640 1360 -640 {}
C {devices/lab_pin} 1340 -640 1 0 {name=l14
sig_type=std_logic
lab=g2}
C {devices/vsource} 1390 -640 3 0 {name=VOSP
savecurrent=false
value=\{vosp\}}
N 1420 -640 1440 -640 {}
C {devices/lab_pin} 1440 -640 0 1 {name=l15
sig_type=std_logic
lab=vbp2}
N 1320 -340 1360 -340 {}
C {devices/lab_pin} 1360 -340 0 1 {name=l16
sig_type=std_logic
lab=VCP}
N 1320 -160 1360 -160 {}
C {devices/lab_pin} 1360 -160 0 1 {name=l17
sig_type=std_logic
lab=VCN}
N 1320 0 1360 0 {}
C {devices/lab_pin} 1360 0 0 1 {name=l18
sig_type=std_logic
lab=cmg}
C {devices/lab_wire} 1280 -80 0 1 {name=l19
sig_type=std_logic
lab=sb}
C {xk/dabg_sw4} 700 -500 0 0 {name=xsw}
N 320 -610 320 -590 {}
N 320 -590 570 -590 {}
N 570 -590 570 -560 {}
C {devices/lab_wire} 440 -590 0 0 {name=l20
sig_type=std_logic
lab=d1}
N 1280 -610 1280 -590 {}
N 1280 -590 830 -590 {}
N 830 -590 830 -560 {}
C {devices/lab_wire} 1040 -590 0 0 {name=l21
sig_type=std_logic
lab=d2}
N 0 -520 530 -520 {}
N 0 -480 530 -480 {}
N 870 -500 900 -500 {}
C {devices/lab_pin} 900 -500 0 1 {name=l22
sig_type=std_logic
lab=VDD}
N 570 -440 570 -400 {}
N 320 -400 620 -400 {}
N 320 -400 320 -370 {}
C {devices/lab_wire} 440 -400 0 0 {name=l23
sig_type=std_logic
lab=fa}
N 830 -440 830 -400 {}
N 830 -400 1280 -400 {}
N 1280 -400 1280 -370 {}
C {devices/lab_wire} 1160 -400 0 0 {name=l24
sig_type=std_logic
lab=fb}
N 320 -250 440 -250 {}
C {devices/opin} 440 -250 0 0 {name=p25
lab=OUTN}
N 1280 -250 1160 -250 {}
C {devices/opin} 1160 -250 0 1 {name=p26
lab=OUTP}
C {sky130_fd_pr/npn_05v5} 600 -100 0 0 {name=Q1
model=npn_05v5_W1p00L1p00
m=1
spiceprefix=X
xgroups=pair_in:model,m}
C {devices/lab_pin} 620 -100 0 1 {name=l27
sig_type=std_logic
lab=VSS}
C {sky130_fd_pr/npn_05v5} 1080 -100 0 1 {name=Q2
model=npn_05v5_W1p00L1p00
m=1
spiceprefix=X
xgroups=pair_in:model,m}
C {devices/lab_pin} 1060 -100 0 0 {name=l28
sig_type=std_logic
lab=VSS}
N 620 -130 620 -400 {}
N 1060 -130 1060 -400 {}
C {devices/ipin} 460 -100 0 0 {name=p29
lab=INP}
N 460 -100 490 -100 {}
C {devices/vsource} 520 -100 1 0 {name=VOSQ
savecurrent=false
value="pwl(0 \{vosq\} \{tstep\} \{vosq\} \{tstep+10n\} \{vosq+vstep\})"}
N 550 -100 580 -100 {}
C {devices/lab_pin} 565 -100 1 0 {name=l30
sig_type=std_logic
lab=b1}
C {devices/ipin} 1180 -100 0 1 {name=p31
lab=INN}
N 1100 -100 1180 -100 {}
N 620 -70 620 -50 {}
C {devices/lab_pin} 620 -60 0 1 {name=l32
sig_type=std_logic
lab=e1}
C {sky130_fd_pr/res_xhigh_po_0p69} 620 -20 0 0 {name=RE1
L=9
model=res_xhigh_po_0p69
spiceprefix=X
mult=1
xgroups=rdeg_in:L,mult}
C {devices/lab_pin} 600 -20 0 0 {name=l33
sig_type=std_logic
lab=VSS}
N 1060 -70 1060 -50 {}
C {devices/lab_pin} 1060 -60 0 0 {name=l34
sig_type=std_logic
lab=e2}
C {sky130_fd_pr/res_xhigh_po_0p69} 1060 -20 0 0 {name=RE2
L=9
model=res_xhigh_po_0p69
spiceprefix=X
mult=1
xgroups=rdeg_in:L,mult}
C {devices/lab_pin} 1040 -20 0 0 {name=l35
sig_type=std_logic
lab=VSS}
N 620 10 620 40 {}
N 620 40 1060 40 {}
N 1060 40 1060 10 {}
C {devices/lab_wire} 720 40 0 0 {name=l36
sig_type=std_logic
lab=tail}
C {sky130_fd_pr/nfet3_g5v0d10v5} 840 80 0 0 {name=MN5t
W=20
L=2
body=VSS
nf=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0
sb=0
sd=0
mult=1
model=nfet_g5v0d10v5
spiceprefix=X}
N 860 40 860 50 {}
N 860 110 860 140 {}
N 780 80 820 80 {}
C {devices/lab_pin} 780 80 0 0 {name=l37
sig_type=std_logic
lab=VBN}
C {sky130_fd_pr/nfet3_g5v0d10v5} 1540 -260 0 0 {name=MN5
W=20
L=1
body=VSS
nf=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0
sb=0
sd=0
mult=1
model=nfet_g5v0d10v5
spiceprefix=X
xgroups=pair_cm:W,L,nf,mult}
C {sky130_fd_pr/nfet3_g5v0d10v5} 1820 -260 0 1 {name=MN6
W=20
L=1
body=VSS
nf=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0
sb=0
sd=0
mult=1
model=nfet_g5v0d10v5
spiceprefix=X
xgroups=pair_cm:W,L,nf,mult}
N 1560 -290 1560 -700 {}
N 1800 -290 1800 -700 {}
N 1560 -230 1560 -200 {}
N 1560 -200 1800 -200 {}
N 1800 -200 1800 -230 {}
N 1680 -200 1680 -30 {}
C {devices/lab_wire} 1680 -140 0 0 {name=l38
sig_type=std_logic
lab=cmg}
C {sky130_fd_pr/nfet3_g5v0d10v5} 1660 0 0 0 {name=MNcm
W=5
L=2
body=VSS
nf=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0
sb=0
sd=0
mult=1
model=nfet_g5v0d10v5
spiceprefix=X}
N 1680 30 1680 140 {}
N 1600 0 1640 0 {}
C {devices/lab_pin} 1600 0 0 0 {name=l39
sig_type=std_logic
lab=VBN}
N 1480 -260 1520 -260 {}
C {devices/lab_pin} 1480 -260 0 0 {name=l40
sig_type=std_logic
lab=OUTN}
N 1840 -260 1880 -260 {}
C {devices/lab_pin} 1880 -260 0 1 {name=l41
sig_type=std_logic
lab=OUTP}
C {sky130_fd_pr/pfet3_g5v0d10v5} 2340 -640 0 0 {name=MP0
W=3
L=6
body=VDD
nf=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0
sb=0
sd=0
mult=1
model=pfet_g5v0d10v5
spiceprefix=X
xgroups=mirror_src:L,nf}
N 2360 -670 2360 -700 {}
N 2320 -640 2300 -640 {}
N 2300 -640 2300 -580 {}
N 2300 -580 2360 -580 {}
C {devices/lab_pin} 2300 -610 0 0 {name=l42
sig_type=std_logic
lab=vbp2}
N 2360 -610 2360 -30 {}
C {sky130_fd_pr/nfet3_g5v0d10v5} 2340 0 0 0 {name=MN0
W=10
L=2
body=VSS
nf=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0
sb=0
sd=0
mult=1
model=nfet_g5v0d10v5
spiceprefix=X}
N 2280 0 2320 0 {}
C {devices/lab_pin} 2280 0 0 0 {name=l43
sig_type=std_logic
lab=VBN}
N 2360 30 2360 140 {}
T {2 uA} 320 -740 0 0 0.25 0.25 {hcenter=true}
T {2 uA} 1280 -740 0 0 0.25 0.25 {hcenter=true}
T {0.25 uA} 1560 -740 0 0 0.25 0.25 {hcenter=true}
T {0.25 uA} 1800 -740 0 0 0.25 0.25 {hcenter=true}
T {1 uA} 2360 -740 0 0 0.25 0.25 {hcenter=true}
T {1 uA} 320 155 0 0 0.25 0.25 {hcenter=true}
T {2 uA (tail)} 860 155 0 0 0.25 0.25 {hcenter=true}
T {1 uA} 1280 155 0 0 0.25 0.25 {hcenter=true}
T {0.5 uA} 1680 155 0 0 0.25 0.25 {hcenter=true}
