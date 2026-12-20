v {xschem version=3.4.8RC file_version=1.3}
G {}
K {}
V {}
S {}
F {}
E {}
T {dabg_sw4: chop4's four-switch cross-bar with minimum-width 5 V PMOS switches, 0.42/0.5, bodies on VDD (loop 81, 2026-12-08). P1B low: A1-B1 and A2-B2. P2B low: A1-B2 and A2-B1.} 100 -800 0 0 0.4 0.4 {}
T {Made for the current swap of dabg_gm1: a current-steering switch pays only Vsd for its Ron (26 k, 52 mV at 2 uA), while its overlap + channel charge scales with W and is what reaches the output} 100 -750 0 0 0.25 0.25 {}
T {as swap-edge ripple (draft 2's 2/0.5: -0.42 mV at VREF per edge). The signal choppers of bz_amp keep chop4 (loop 77: their Ron is in the ripple budget there).} 100 -725 0 0 0.25 0.25 {}
C {devices/iopin} 100 -300 0 1 {name=p4
lab=A1}
C {devices/iopin} 100 0 0 1 {name=p5
lab=A2}
C {devices/iopin} 700 -300 0 0 {name=p6
lab=B1}
C {devices/iopin} 700 0 0 0 {name=p7
lab=B2}
C {devices/ipin} 100 -600 0 0 {name=p8
lab=P1B}
N 100 -600 160 -600 {}
C {devices/ipin} 100 -560 0 0 {name=p10
lab=P2B}
N 100 -560 160 -560 {}
C {devices/iopin} 100 -660 0 1 {name=p12
lab=VDD}
N 100 -660 160 -660 {}
C {sky130_fd_pr/pfet3_g5v0d10v5} 400 -280 3 0 {name=S1
W=0.42
L=0.5
body=VDD
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')" nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X
}
C {sky130_fd_pr/pfet3_g5v0d10v5} 400 -430 3 0 {name=S4
W=0.42
L=0.5
body=VDD
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')" nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X
}
C {sky130_fd_pr/pfet3_g5v0d10v5} 400 -130 3 0 {name=S3
W=0.42
L=0.5
body=VDD
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')" nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X
}
C {sky130_fd_pr/pfet3_g5v0d10v5} 400 20 3 0 {name=S2
W=0.42
L=0.5
body=VDD
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')" nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X
}
N 100 -300 370 -300 {}
N 100 0 370 0 {}
N 300 -300 300 -150 {}
N 300 -150 370 -150 {}
N 200 0 200 -450 {}
N 200 -450 370 -450 {}
N 430 -300 700 -300 {}
N 430 -450 560 -450 {}
N 560 -450 560 -300 {}
N 430 0 700 0 {}
N 430 -150 520 -150 {}
N 520 -150 520 0 {}
N 400 -260 400 -240 {}
C {devices/lab_pin} 400 -240 0 1 {name=l1
sig_type=std_logic
lab=P1B}
N 400 40 400 60 {}
C {devices/lab_pin} 400 60 0 1 {name=l2
sig_type=std_logic
lab=P1B}
N 400 -110 400 -90 {}
C {devices/lab_pin} 400 -90 0 1 {name=l3
sig_type=std_logic
lab=P2B}
N 400 -410 400 -390 {}
C {devices/lab_pin} 400 -390 0 1 {name=l4
sig_type=std_logic
lab=P2B}
