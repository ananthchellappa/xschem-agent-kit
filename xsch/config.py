"""Project settings (xsch.ini) and xschem-claude's library registry (library.defs).

xsch.ini is looked for in the working directory and its parents; $XSCH_CONFIG names one
directly. It saves repeating the same options on every command:

    [xsch]
    xschem = ~/xschem-claude/src/xschem
    rcfile = xschemrc
    defs   = ~/xschem-claude/sky130A/xschem_libs/library.defs
             library.defs
    lib    =                      (extra library roots, one per line; rarely needed with defs)
    outdir = xsch_out
    external =                    (cells whose body is not a schematic and that the simulation
                                   supplies, a Verilog-A model for one: `xsch erc` accepts their
                                   empty body in the netlist)

A relative path is taken from the file's own directory; ~ and ${VAR} are expanded. A
command-line option wins over the environment ($XSCHEM, $XSCH_LIBS), which wins over the file.

library.defs is the registry xschem-claude itself reads (through XSCHEM_LIBRARY_DEFS in the rc):
lines `DEFINE <name> <path>`, with # comments; ${VAR} and a leading ~ are expanded, a relative
path is taken from the defs file's directory, and the last definition of a name wins. Reading
the same files here lets the kit find a symbol exactly where xschem finds it.
"""
from __future__ import annotations

import configparser
import os
import re
from dataclasses import dataclass, field

NAME = "xsch.ini"


@dataclass
class Settings:
    path: str | None = None            # the xsch.ini that was read, if any
    xschem: str | None = None
    rcfile: str | None = None
    defs: list[str] = field(default_factory=list)
    libs: list[str] = field(default_factory=list)
    outdir: str = ""
    external: list[str] = field(default_factory=list)   # cells whose empty body in the netlist is accepted


def _expand(path: str, base: str) -> str:
    path = os.path.expanduser(re.sub(r"\$\{(\w+)\}", lambda m: os.environ.get(m.group(1), m.group(0)), path.strip()))
    return os.path.normpath(os.path.join(base, path))


def find_config(start: str | None = None) -> str | None:
    explicit = os.environ.get("XSCH_CONFIG")
    if explicit:
        return explicit if os.path.isfile(explicit) else None
    d = os.path.abspath(start or os.getcwd())
    while True:
        cand = os.path.join(d, NAME)
        if os.path.isfile(cand):
            return cand
        up = os.path.dirname(d)
        if up == d:
            return None
        d = up


def load(start: str | None = None) -> Settings:
    """The settings of the nearest xsch.ini; defaults (outdir xsch_out here) when there is none."""
    path = find_config(start)
    if not path:
        return Settings(outdir=os.path.join(os.path.abspath(start or os.getcwd()), "xsch_out"))
    cp = configparser.ConfigParser(interpolation=None)
    cp.read(path, encoding="utf-8")
    sec = cp["xsch"] if cp.has_section("xsch") else {}
    base = os.path.dirname(os.path.abspath(path))

    def one(key: str) -> str | None:
        v = (sec.get(key) or "").strip()
        return _expand(v, base) if v else None

    def many(key: str) -> list[str]:
        return [_expand(v, base) for v in (sec.get(key) or "").splitlines() if v.strip()]

    return Settings(path, one("xschem"), one("rcfile"), many("defs"), many("lib"),
                    one("outdir") or os.path.join(base, "xsch_out"), (sec.get("external") or "").split())


def read_defs(files: list[str]) -> dict[str, str]:
    """{library name: directory} from library.defs files, read in order; a missing file is skipped."""
    out: dict[str, str] = {}
    for f in files:
        if not os.path.isfile(f):
            continue
        base = os.path.dirname(os.path.abspath(f))
        with open(f, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                m = re.match(r"DEFINE\s+(\S+)\s+(.+)$", line.strip())
                if m:
                    out[m.group(1)] = _expand(m.group(2), base)
    return out


def workarea_paths(checkout: str, pdk: str) -> list[tuple[str, str]]:
    """The Tcl variables a workarea's launch rc points into the workarea: its model directories,
    which symbols name in their netlist text (sky130's corner block: $::SKYWATER_MODELS). Read
    from the rc's `set ::NAME [file join $_ws ...]` lines, so a new workarea needs no entry here."""
    try:
        with open(os.path.join(checkout, pdk, "cadence_style_rc"), encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return []
    out = []
    for m in re.finditer(r"^set (::\w+)\s+\[file join \$_ws ([^\]\[$]+)\]\s*$", text, re.M):
        path = os.path.join(checkout, pdk, *m.group(2).split())
        if os.path.exists(path):
            out.append((m.group(1), path))
    return out


def init_project(directory: str, checkout: str, pdk: str = "sky130A",
                 libs: list[tuple[str, str]] | None = None) -> list[tuple[str, str]]:
    """Write xsch.ini, xschemrc and library.defs for a project that draws with one PDK workarea of
    an xschem-claude checkout. A file that exists is left alone. Returns [(path, written|kept)].

    The rc registers the workarea's libraries and the project's own, and sets the workarea's
    model directories, which a bench's netlist names (workarea_paths). Anything else about
    simulation is the workarea's own rc's business.
    """
    directory = os.path.abspath(directory)
    checkout = os.path.abspath(os.path.expanduser(checkout))
    binary = os.path.join(checkout, "src", "xschem")
    pdk_defs = os.path.join(checkout, pdk, "xschem_libs", "library.defs")
    for what, p in (("xschem binary", binary), (f"registry of the {pdk} workarea", pdk_defs)):
        if not os.path.isfile(p):
            raise FileNotFoundError(f"{what} not found: {p}")
    defines = "".join(f"DEFINE {n} {d}\n" for n, d in (libs or []))
    models = "".join(f"set {var} {{{path}}}\n" for var, path in workarea_paths(checkout, pdk))
    if models:
        models = "# the workarea's model directories, which the netlist text of its symbols names\n" + models
    files = {
        "library.defs": "# this project's own libraries: DEFINE <name> <directory>, relative to this file.\n"
                        "# Read by xschemrc (for xschem) and by xsch.ini (for the kit).\n"
                        + (defines or "# DEFINE mylib lib/mylib\n"),
        "xschemrc": "# written by `xsch init`: the PDK workarea's libraries and this project's own, by registry.\n"
                    "# XSCHEM_LIBRARY_DEFS is a colon-separated string, not a Tcl list.\n"
                    f"set XSCHEM_LIBRARY_DEFS \"{pdk_defs}:[file join [file dirname [file normalize [info script]]] library.defs]\"\n"
                    "set XSCHEM_LIBRARY_PATH {}\n" + models,
        NAME: "# settings of the xsch command (xschem-agent-kit); relative paths start at this file\n"
              f"[xsch]\nxschem = {binary}\nrcfile = xschemrc\ndefs =\n    {pdk_defs}\n    library.defs\noutdir = xsch_out\n",
    }
    done = []
    os.makedirs(directory, exist_ok=True)
    for name, text in files.items():
        p = os.path.join(directory, name)
        if os.path.exists(p):
            done.append((p, "kept"))
            continue
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        done.append((p, "written"))
    for _, d in libs or []:
        os.makedirs(os.path.join(directory, d), exist_ok=True)
    return done
