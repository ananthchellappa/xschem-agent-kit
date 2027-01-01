v {xschem version=3.4.8RC file_version=1.3}
G {}
K {}
V {}
S {}
F {}
E {}
T {tb_miller_ota: unity-gain buffer; operating point, supply current, 100 mV step} -595 -358 0 0 0.4 0.4 {}
C {xk/miller_ota} 0 0 0 0 {name=x1}
C {devices/vsource} -580 -170 0 0 {name=VSUP
value=\{vsup\}}
C {devices/vsource} 0 -170 0 0 {name=VDUT
value=0
savecurrent=true}
C {devices/isource} -480 -170 0 0 {name=IB
value=\{ib\}}
C {devices/vsource} -400 50 0 0 {name=VIN
value="pulse(\{vcm\} \{vcm+vstep\} 1u 1n 1n 1 2)"}
C {devices/capa} 180 70 0 0 {name=CL
value=\{cl\}}
C {devices/isource} 280 70 0 0 {name=ILOAD
value=\{iload\}}
C {devices/code_shown} 440 -200 0 0 {name=PARAMS
only_toplevel=false
value=".param vsup=5
.param vcm=2.5
.param vstep=0.1
.param ib=5u
.param cl=2p
.param iload=0"}
C {sky130_fd_pr/corner} 440 -20 0 0 {name=CORNER
only_toplevel=false
corner=tt}
C {devices/code_shown} 440 160 0 0 {name=SIM
only_toplevel=false
value=".control
save all
op
write tb_miller_ota.raw
print v(out) v(inp) i(vdut)
tran 2n 3u
meas tran v_end find v(out) at=2.9u
meas tran t_rise trig v(out) val=2.51 rise=1 targ v(out) val=2.59 rise=1
.endc"}
C {devices/gnd} 20 80 0 0 {name=l1
lab=0}
C {devices/gnd} -580 -140 0 0 {name=l2
lab=0}
C {devices/gnd} -400 80 0 0 {name=l3
lab=0}
C {devices/gnd} 180 100 0 0 {name=l4
lab=0}
C {devices/gnd} 280 100 0 0 {name=l5
lab=0}
N 0 -80 0 -140 {}
N -100 -20 -400 -20 {}
N -400 -20 -400 20 {}
N -100 20 -140 20 {}
N 100 0 280 0 {}
N 180 0 180 40 {}
N 280 0 280 40 {}
N 140 0 140 180 {}
N 140 180 -140 180 {}
N -140 180 -140 20 {}
N -580 -240 0 -240 {}
N 0 -200 0 -240 {}
N -580 -200 -580 -240 {}
N -480 -200 -480 -240 {}
N -480 140 -20 140 {}
N -480 -140 -480 140 {}
N -20 80 -20 140 {}
C {devices/lab_pin} 0 -110 0 1 {name=l6
sig_type=std_logic
lab=VDD_DUT}
C {devices/lab_wire} -220 -20 0 0 {name=l7
sig_type=std_logic
lab=INP}
C {devices/lab_wire} 30 180 0 0 {name=l8
sig_type=std_logic
lab=OUT}
C {devices/lab_wire} -210 -240 0 0 {name=l9
sig_type=std_logic
lab=VDD}
C {devices/lab_wire} -290 140 0 0 {name=l10
sig_type=std_logic
lab=IB}
