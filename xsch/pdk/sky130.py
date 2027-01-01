"""sky130A (open_pdks) device helpers for xsch.Sheet.

Symbol geometry of the open_pdks sky130_fd_pr symbols, rot 0 flip 0, for orientation only
(read the real numbers with `xsch symbol sky130_fd_pr/nfet3_g5v0d10v5`):
  nfet3_*: D (20,-30) G (-20,0) S (20,30)       pfet3_*: S (20,-30) G (-20,0) D (20,30)
  flip 1 mirrors x (gate on the right); rot 3 turns a vertical device into a horizontal switch
  res_*_0p69: P (0,-30) M (0,30) B (-20,0)      cap_mim_m3_1: c0 (0,-30) c1 (0,30)
  res_generic_m1..m5: P (0,-30) M (0,30)        (a metal resistor: two leads, W and L)
  npn_05v5: c (20,-30) b (-20,0) e (20,30) s (20,0)
"""
from __future__ import annotations

import re

from ..schfile import Sheet

LIB = "sky130_fd_pr"

# the attribute set of the open_pdks FET symbols: areas and perimeters from W and nf, as the
# symbols' own defaults compute them
FET_ATTRS = {
    "nf": "1",
    "ad": "expr('int((@nf + 1)/2) * @W / @nf * 0.29')",
    "pd": "expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')",
    "as": "expr('int((@nf + 2)/2) * @W / @nf * 0.29')",
    "ps": "expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')",
    "nrd": "expr('0.29 / @W ')",
    "nrs": "expr('0.29 / @W ')",
    "sa": "0", "sb": "0", "sd": "0",
}

FET_MODELS = {
    # kind: (3-terminal symbol, model)
    "n": ("nfet3_g5v0d10v5", "nfet_g5v0d10v5"),       # 5 V NMOS
    "p": ("pfet3_g5v0d10v5", "pfet_g5v0d10v5"),       # 5 V PMOS
    "n18": ("nfet3_01v8", "nfet_01v8"),               # 1.8 V NMOS
    "p18": ("pfet3_01v8", "pfet_01v8"),               # 1.8 V PMOS
    "nvt": ("nfet3_05v0_nvt", "nfet_05v0_nvt"),       # 5 V native NMOS
}


def fet_attrs(kind: str, W, L, body: str, mult=1) -> dict[str, str]:
    attrs = {"W": str(W), "L": str(L), "body": body}
    attrs.update(FET_ATTRS)
    attrs["mult"] = str(mult)
    attrs["model"] = FET_MODELS[kind][1]
    attrs["spiceprefix"] = "X"
    return attrs


def fet(s: Sheet, name: str, kind: str, x: float, y: float, W, L, body: str,
        flip: int = 0, rot: int = 0, mult: int = 1, lib: str = LIB) -> None:
    """A 3-terminal FET symbol; body is the net name the symbol's body attribute takes."""
    return s.inst(f"{lib}/{FET_MODELS[kind][0]}", name, x, y, rot, flip, fet_attrs(kind, W, L, body, mult))


METAL_RES = re.compile(r"res_generic_(m[1-5]|l1)")


def res_metal(s: Sheet, name: str, x: float, y: float, W, L, layer: str = "m1", flip: int = 0, rot: int = 0,
              lib: str = LIB):
    """A metal resistor (res_generic_m1 ... m5, l1): two leads, W and L in um. It is what breaks
    a loop inside a design cell, because it can exist in the layout as well."""
    model = f"res_generic_{layer}"
    return s.inst(f"{lib}/{model}", name, x, y, rot, flip, {"W": str(W), "L": str(L), "model": model, "mult": "1"})


def res(s: Sheet, name: str, x: float, y: float, L, ns: int = 1, width: str = "0p69",
        kind: str = "xhigh_po", flip: int = 0, rot: int = 0, lib: str = LIB) -> None:
    """A fixed-width poly resistor (res_xhigh_po_0p69 etc.); L in um; ns = series count where the
    symbol supports it (resistor values are set by unit count, never by a long single segment)."""
    model = f"res_{kind}_{width}"
    attrs = {"L": str(L), "model": model, "spiceprefix": "X", "mult": "1"}
    if ns != 1:
        attrs["ns"] = str(ns)
    return s.inst(f"{lib}/{model}", name, x, y, rot, flip, attrs)


def cap_mim(s: Sheet, name: str, x: float, y: float, W, L, MF: int = 1, flip: int = 0, rot: int = 0,
            model: str = "cap_mim_m3_1", lib: str = LIB) -> None:
    return s.inst(f"{lib}/{model}", name, x, y, rot, flip,
           {"model": model, "W": str(W), "L": str(L), "MF": str(MF), "spiceprefix": "X"})


def npn(s: Sheet, name: str, x: float, y: float, m: int = 1, flip: int = 0,
        substrate: str | None = "VSS", model: str = "npn_05v5_W1p00L1p00", lib: str = LIB):
    """npn_05v5 with its substrate pin labelled (the pin sits on the device axis at (20,0)).
    Returns the placed pins, like Sheet.inst."""
    pins = s.inst(f"{lib}/npn_05v5", name, x, y, 0, flip, {"model": model, "m": str(m), "spiceprefix": "X"})
    if substrate:
        s.lab(x - 20 if flip else x + 20, y, substrate, flip=0 if flip else 1)
    return pins


CORNER = LIB + "/corner"      # the model corner block of a bench: Bench.corner("tt")

# ------------------------------------------------------------------------------ for xsch.place
# The kinds of a Cell.devices() line and the nets each takes, upper lead first for two-lead kinds.
KINDS = {
    "n": "d g s [b]", "p": "d g s [b]", "n18": "d g s [b]", "p18": "d g s [b]", "nvt": "d g s [b]",
    "npn": "c b e [sub]", "pnp": "c b e", "res": "p m [b]", "cap": "c0 c1",
}


def device(kind: str, nets: list[str], par: dict[str, str], vdd: str, vss: str, lib: str = LIB) -> dict:
    """What Cell.dev needs for one devices() line: symbol, {pin: net}, attributes, the pins of
    the current path, the gate, and whether the device hangs from the upper rail. par holds the
    line's key=value pairs; the ones this kind does not know become attributes as given."""
    want = KINDS[kind].split()
    need = len([w for w in want if not w.startswith("[")])
    if not need <= len(nets) <= len(want):
        raise ValueError(f"kind {kind} takes the nets {KINDS[kind]}, got {len(nets)}")
    par = dict(par)
    if kind in FET_MODELS:
        if "W" not in par or "L" not in par:
            raise ValueError(f"kind {kind} needs W= and L=")
        hang = kind.startswith("p")
        body = nets[3] if len(nets) > 3 else (vdd if hang else vss)
        attrs = fet_attrs(kind, par.pop("W"), par.pop("L"), body, par.pop("mult", 1))
        attrs.update(par)
        return dict(symref=f"{lib}/{FET_MODELS[kind][0]}", nets=dict(zip("DGS", nets)), attrs=attrs,
                    leads=("D", "S"), ctl="G", hang=hang)
    if kind == "npn":
        attrs = {"model": par.pop("model", "npn_05v5_W1p00L1p00"), "m": str(par.pop("m", 1)), "spiceprefix": "X", **par}
        pins = dict(zip("cbe", nets), s=nets[3] if len(nets) > 3 else vss)
        return dict(symref=f"{lib}/npn_05v5", nets=pins, attrs=attrs, leads=("c", "e"), ctl="b", hang=False)
    if kind == "pnp":
        attrs = {"model": par.pop("model", "pnp_05v5_W3p40L3p40"), "m": str(par.pop("m", 1)), "spiceprefix": "X", **par}
        return dict(symref=f"{lib}/pnp_05v5", nets=dict(zip(("collector", "base", "emitter"), nets)), attrs=attrs,
                    leads=("emitter", "collector"), ctl="base", hang=True)
    if kind == "res":
        model = par.pop("model", "res_xhigh_po_0p69")
        if METAL_RES.fullmatch(model):      # metal or local interconnect: two leads, W and L, no body
            if "W" not in par or "L" not in par or len(nets) > 2:
                raise ValueError(f"{model} takes the nets p m and needs W= and L=")
            attrs = {"W": str(par.pop("W")), "L": str(par.pop("L")), "model": model, "mult": str(par.pop("mult", 1)), **par}
            return dict(symref=f"{lib}/{model}", nets={"P": nets[0], "M": nets[1]}, attrs=attrs, leads=("P", "M"))
        if "L" not in par:
            raise ValueError("kind res needs L=")
        attrs = {"L": str(par.pop("L")), "model": model, "spiceprefix": "X", "mult": str(par.pop("mult", 1)), **par}
        pins = {"P": nets[0], "M": nets[1], "B": nets[2] if len(nets) > 2 else vss}
        return dict(symref=f"{lib}/{model}", nets=pins, attrs=attrs, leads=("P", "M"))
    model = par.pop("model", "cap_mim_m3_1")
    attrs = {"model": model, "W": str(par.pop("W", 2)), "L": str(par.pop("L", 2)), "MF": str(par.pop("MF", 1)),
             "spiceprefix": "X", **par}
    return dict(symref=f"{lib}/{model}", nets=dict(zip(("c0", "c1"), nets)), attrs=attrs, leads=("c0", "c1"))
