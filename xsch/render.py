"""Render a schematic to PNG with xschem under a private X server.

The picture is an input and an output of drawing (CONVENTIONS.md): render, then look at it at
the zoom a reader would use. A render needs a display: xvfb-run starts one, with a throwaway
HOME and without the caller's DISPLAY.

With `annotate`, the operating point of a raw file is shown on the sheet, as xschem's
Op Annotate does: voltages at the labels that show them, and the current at every source and
meter (a bench's 0 V source on the DUT's supply pin shows the DUT's current).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile

from .netlist import find_xschem


def render(sch: str, png: str, rcfile: str | None = None, xschem: str | None = None,
           size: tuple[int, int] = (2560, 1400), zoom_box: tuple[float, float, float, float] | None = None,
           display: str | None = None, timeout: float = 240, env: dict[str, str] | None = None,
           annotate: str | None = None) -> str:
    """Write png of sch (whole sheet, or the zoom_box x1 y1 x2 y2 in sheet units). Returns the png path.
    annotate names a raw file whose operating point is shown on the sheet."""
    sch = os.path.abspath(sch)
    png = os.path.abspath(png)
    noop = png + ".noop"                 # the script leaves this when the raw file gave no operating point
    if annotate:
        annotate = os.path.abspath(annotate)
        if not os.path.isfile(annotate):
            raise FileNotFoundError(f"no raw file {annotate}: a bench writes one with `write <bench>.raw` after `op` "
                                    "in its simulator block, when the simulator runs in the output directory")
    os.makedirs(os.path.dirname(png), exist_ok=True)
    if os.path.exists(png):
        os.remove(png)
    w, h = size
    script = f"wm geometry . {w}x{h}+0+0; update; xschem load {sch}; "
    if annotate:                         # annot_show is off in a headless run: without it the values are read and not drawn
        script += (f"xschem annotate_op {{{annotate}}}; "
                   f"if {{[xschem raw loaded] < 0}} {{close [open {{{noop}}} w]; exit}}; set ::annot_show 1; ")
    script += "xschem zoom_full; update; "
    if zoom_box:
        script += "xschem zoom_box %g %g %g %g; update; " % tuple(zoom_box)
    if annotate:
        script += "xschem redraw; update; "
    script += f"xschem print png {png}; exit"
    cmd = [find_xschem(xschem), "-q", "--norecent"]
    if rcfile:
        cmd += ["--rcfile", os.path.abspath(rcfile)]
    cmd += ["--command", script]
    if display is None:
        if not shutil.which("xvfb-run"):
            raise FileNotFoundError("xvfb-run not found; install Xvfb or pass display=':N'")
        cmd = ["xvfb-run", "-a", "-s", f"-screen 0 {w}x{h + 100}x24"] + cmd
    with tempfile.TemporaryDirectory(prefix="xsch_home_") as home:
        e = dict(os.environ)
        e["HOME"] = home
        if display is not None:
            e["DISPLAY"] = display
        else:
            e.pop("DISPLAY", None)
        e.update(env or {})
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=e)
        except subprocess.TimeoutExpired as ex:
            raise RuntimeError(f"xschem render timed out after {timeout}s") from ex
    if os.path.exists(noop):
        os.remove(noop)
        raise RuntimeError(f"xschem read no operating point from {annotate}")
    if not os.path.isfile(png) or os.path.getsize(png) == 0:
        raise RuntimeError(f"no PNG written (rc={p.returncode}).\nstdout: {p.stdout[-2000:]}\nstderr: {p.stderr[-2000:]}")
    return png
