v {xschem version=3.4.8RC file_version=1.3}
G {}
K {}
V {}
S {}
F {}
E {}
T {miller_ota: two-stage Miller-compensated OTA, sky130A 5 V devices} -260 -215 0 0 0.4 0.4 {}
T {First stage: pair M1/M2 2 x 4/1 on the tail MN1, load mirror MP1/MP2. Second stage: MP3 on its sink MN2.} -260 -150 0 0 0.25 0.25 {}
T {Rz and Cc lie on the line from the first-stage output o1 to OUT. Bias: IB into the diode MN0, 1 : 2 : 8.} -260 -125 0 0 0.25 0.25 {}
T {Sizes are illustrative, not a design: the mirrors' W = 2 um (above 1.5 x W_min) stands for a headroom choice.} -260 -100 0 0 0.25 0.25 {}
C {devices/iopin} -260 0 0 1 {name=p1
lab=VDD}
C {devices/iopin} -260 600 0 1 {name=p2
lab=VSS}
C {devices/ipin} 920 380 0 1 {name=p3
lab=INP}
C {devices/ipin} 260 380 0 0 {name=p4
lab=INN}
C {devices/ipin} -120 480 0 0 {name=p5
lab=IB}
C {devices/opin} 1260 120 0 0 {name=p6
lab=OUT}
C {sky130_fd_pr/pfet3_g5v0d10v5} 360 60 0 1 {name=MP1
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
C {sky130_fd_pr/pfet3_g5v0d10v5} 820 60 0 0 {name=MP2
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
C {sky130_fd_pr/nfet3_g5v0d10v5} 320 380 0 0 {name=M1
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
C {sky130_fd_pr/nfet3_g5v0d10v5} 860 380 0 1 {name=M2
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
C {sky130_fd_pr/nfet3_g5v0d10v5} 580 540 0 0 {name=MN1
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
C {sky130_fd_pr/pfet3_g5v0d10v5} 1180 60 0 0 {name=MP3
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
C {sky130_fd_pr/nfet3_g5v0d10v5} 1180 540 0 0 {name=MN2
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
C {sky130_fd_pr/nfet3_g5v0d10v5} -20 540 0 0 {name=MN0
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
C {sky130_fd_pr/res_xhigh_po_0p69} 970 280 3 0 {name=Rz
L=4
model=res_xhigh_po_0p69
spiceprefix=X
mult=1}
C {sky130_fd_pr/cap_mim_m3_1} 1070 280 3 0 {name=Cc
model=cap_mim_m3_1
W=20
L=20
MF=1
spiceprefix=X}
N 340 30 340 0 {}
N 840 30 840 0 {}
N 1200 30 1200 0 {}
N 600 570 600 600 {}
N 1200 570 1200 600 {}
N 0 570 0 600 {}
N -260 0 1200 0 {}
N -260 600 1200 600 {}
N 1000 280 1040 280 {}
N -120 480 0 480 {}
N 0 510 0 480 {}
N -40 540 -60 540 {}
N -60 540 -60 480 {}
N 340 120 400 120 {}
N 380 60 800 60 {}
N 340 90 340 120 {}
N 380 60 400 60 {}
N 400 60 400 120 {}
N 340 350 340 120 {}
N 1200 120 1260 120 {}
N 1200 90 1200 120 {}
N 1200 510 1200 120 {}
N 1100 280 1200 280 {}
N 1200 280 1200 120 {}
N 840 120 1140 120 {}
N 840 90 840 120 {}
N 840 350 840 120 {}
N 1160 60 1140 60 {}
N 1140 60 1140 120 {}
N 940 280 840 280 {}
N 840 280 840 120 {}
N 340 440 840 440 {}
N 340 410 340 440 {}
N 840 410 840 440 {}
N 600 510 600 440 {}
N 300 380 260 380 {}
N 880 380 920 380 {}
N 560 540 520 540 {}
N 1160 540 1120 540 {}
C {devices/lab_pin} 970 300 0 1 {name=l7
sig_type=std_logic
lab=VSS}
C {devices/lab_pin} 1020 280 1 0 {name=l8
sig_type=std_logic
lab=nz}
C {devices/lab_wire} 380 120 0 0 {name=l9
sig_type=std_logic
lab=d1}
C {devices/lab_wire} 1000 120 0 0 {name=l10
sig_type=std_logic
lab=o1}
C {devices/lab_wire} 480 440 0 0 {name=l11
sig_type=std_logic
lab=tail}
C {devices/lab_pin} 520 540 0 0 {name=l12
sig_type=std_logic
lab=IB}
C {devices/lab_pin} 1120 540 0 0 {name=l13
sig_type=std_logic
lab=IB}
T {5 uA} 340 -40 0 0 0.25 0.25 {hcenter=true}
T {5 uA} 840 -40 0 0 0.25 0.25 {hcenter=true}
T {40 uA} 1200 -40 0 0 0.25 0.25 {hcenter=true}
T {10 uA (tail)} 600 615 0 0 0.25 0.25 {hcenter=true}
T {40 uA} 1200 615 0 0 0.25 0.25 {hcenter=true}
T {5 uA} 0 615 0 0 0.25 0.25 {hcenter=true}
