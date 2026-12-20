v {xschem version=3.4.8RC file_version=1.3}
G {}
K {}
V {}
S {}
F {}
E {}
T {First stage: pair M1/M2 2 x 4/1 on the tail MN1, load mirror MP1/MP2. Second stage: MP3 on its sink MN2.} -260 -150 0 0 0.25 0.25 {}
T {Rz and Cc lie on the line from the first-stage output o1 to OUT. Bias: IB into the diode MN0, 1 : 2 : 8.} -260 -125 0 0 0.25 0.25 {}
T {Sizes are illustrative, not a design: the mirrors' W = 2 um (above 1.5 x W_min) stands for a headroom choice.} -260 -100 0 0 0.25 0.25 {}
T {miller_ota: two-stage Miller-compensated OTA, sky130A 5 V devices} -260 -215 0 0 0.4 0.4 {}
C {devices/iopin} -260 0 0 1 {name=p1
lab=VDD}
C {devices/iopin} -260 640 0 1 {name=p2
lab=VSS}
C {devices/ipin} 1020 420 0 1 {name=p3
lab=INP}
C {devices/ipin} 280 420 0 0 {name=p4
lab=INN}
C {devices/ipin} -120 520 0 0 {name=p5
lab=IB}
C {devices/opin} 1360 120 0 0 {name=p6
lab=OUT}
C {sky130_fd_pr/pfet3_g5v0d10v5} 380 60 0 1 {name=MP1
W=2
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
xgroups=mirror_load:W,L,nf}
C {sky130_fd_pr/pfet3_g5v0d10v5} 920 60 0 0 {name=MP2
W=2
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
xgroups=mirror_load:W,L,nf}
C {sky130_fd_pr/nfet3_g5v0d10v5} 340 420 0 0 {name=M1
W=4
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
mult=2
model=nfet_g5v0d10v5
spiceprefix=X
xgroups=pair_in:W,L,nf,mult}
C {sky130_fd_pr/nfet3_g5v0d10v5} 960 420 0 1 {name=M2
W=4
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
mult=2
model=nfet_g5v0d10v5
spiceprefix=X
xgroups=pair_in:W,L,nf,mult}
C {sky130_fd_pr/nfet3_g5v0d10v5} 620 580 0 0 {name=MN1
W=2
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
mult=2
model=nfet_g5v0d10v5
spiceprefix=X
xgroups=mirror_bias:W,L,nf}
C {sky130_fd_pr/pfet3_g5v0d10v5} 1280 60 0 0 {name=MP3
W=2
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
mult=8
model=pfet_g5v0d10v5
spiceprefix=X}
C {sky130_fd_pr/nfet3_g5v0d10v5} 1280 580 0 0 {name=MN2
W=2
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
mult=8
model=nfet_g5v0d10v5
spiceprefix=X
xgroups=mirror_bias:W,L,nf}
C {sky130_fd_pr/nfet3_g5v0d10v5} -20 580 0 0 {name=MN0
W=2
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
spiceprefix=X
xgroups=mirror_bias:W,L,nf}
C {sky130_fd_pr/res_xhigh_po_0p69} 1070 320 3 0 {name=Rz
L=4
model=res_xhigh_po_0p69
spiceprefix=X
mult=1}
C {sky130_fd_pr/cap_mim_m3_1} 1170 320 3 0 {name=Cc
model=cap_mim_m3_1
W=20
L=20
MF=1
spiceprefix=X}
N 360 30 360 0 {}
N 940 30 940 0 {}
N 1300 30 1300 0 {}
N 640 610 640 640 {}
N 1300 610 1300 640 {}
N 0 610 0 640 {}
N -260 0 1300 0 {}
N -260 640 1300 640 {}
N 1100 320 1140 320 {}
N -120 520 0 520 {}
N 0 550 0 520 {}
N -40 580 -60 580 {}
N -60 580 -60 520 {}
N 360 120 420 120 {}
N 400 60 900 60 {}
N 360 90 360 120 {}
N 400 60 420 60 {}
N 420 60 420 120 {}
N 360 390 360 120 {}
N 1300 120 1360 120 {}
N 1300 90 1300 120 {}
N 1300 550 1300 120 {}
N 1200 320 1300 320 {}
N 1300 320 1300 120 {}
N 940 120 1240 120 {}
N 940 90 940 120 {}
N 940 390 940 120 {}
N 1260 60 1240 60 {}
N 1240 60 1240 120 {}
N 1040 320 940 320 {}
N 940 320 940 120 {}
N 360 480 940 480 {}
N 360 450 360 480 {}
N 940 450 940 480 {}
N 640 550 640 480 {}
N 320 420 280 420 {}
N 980 420 1020 420 {}
N 600 580 560 580 {}
N 1260 580 1220 580 {}
C {devices/lab_pin} 1070 340 0 1 {name=l7
sig_type=std_logic
lab=VSS}
C {devices/lab_pin} 1120 320 1 0 {name=l8
sig_type=std_logic
lab=nz}
C {devices/lab_wire} 400 120 0 0 {name=l9
sig_type=std_logic
lab=d1}
C {devices/lab_wire} 1100 120 0 0 {name=l10
sig_type=std_logic
lab=o1}
C {devices/lab_wire} 800 480 0 0 {name=l11
sig_type=std_logic
lab=tail}
C {devices/lab_pin} 560 580 0 0 {name=l12
sig_type=std_logic
lab=IB}
C {devices/lab_pin} 1220 580 0 0 {name=l13
sig_type=std_logic
lab=IB}
T {5 uA} 336 -40 0 0 0.25 0.25 {}
T {5 uA} 916 -40 0 0 0.25 0.25 {}
T {40 uA} 1270 -40 0 0 0.25 0.25 {}
T {10 uA (tail)} 568 655 0 0 0.25 0.25 {}
T {40 uA} 1270 655 0 0 0.25 0.25 {}
T {5 uA} -24 655 0 0 0.25 0.25 {}
