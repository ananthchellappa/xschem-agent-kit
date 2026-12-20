"""Unit tests for xsch that need no xschem binary:  python3 -m unittest discover -s tests"""
import contextlib
import io
import os
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from xsch import bench, check, config, connect, geom, groups, netlist, place, schfile  # noqa: E402
from xsch.__main__ import main  # noqa: E402

os.environ["XSCH_CONFIG"] = os.devnull   # no xsch.ini of the machine leaks into the tests

SCH = """v {xschem version=3.4.8RC file_version=1.3}
G {}
K {}
V {}
S {}
F {}
E {}
T {a title with \\{braces\\}} 0 -100 0 0 0.4 0.4 {}
N 0 0 100 0 {lab=A}
C {devices/vsource} 100 30 1 0 {name=V1
savecurrent=false
value="pwl(0 \\{a\\} \\{b\\} \\{c\\})"}
C {devices/lab_pin} 0 0 0 0 {name=l1
sig_type=std_logic
lab=A}
"""

OLD = """* old
XM1 net1 G VSS VSS sky130_fd_pr__nfet_g5v0d10v5 L=1 W=10 nf=1
+ mult=1
XM2 OUT net1 VDD VDD sky130_fd_pr__pfet_g5v0d10v5 L=1 W=20 nf=1 mult=1
V1 net2 G {vos}
R1 net2 IN 1k
x1 OUT net1 sub
.subckt sub A B
XS1 A B VDD VDD sky130_fd_pr__pfet_g5v0d10v5 L=0.5 W=0.42
.ends
.end
"""
NEW_RENAMED = OLD.replace("net1", "d1").replace("net2", "gin")
NEW_REORDERED = OLD.replace("XM1 net1", "XM9 net1")
NEW_SHORT = OLD.replace("V1 net2 G {vos}", "V1 G G {vos}")


class ParseTests(unittest.TestCase):
    def test_records_and_multiline_attrs(self):
        recs = schfile.parse(SCH)
        kinds = [r.kind for r in recs]
        self.assertEqual(kinds, ["v", "G", "K", "V", "S", "F", "E", "T", "N", "C", "C"])
        t = recs[7]
        self.assertEqual(t.text, "a title with {braces}")
        self.assertEqual(t.size, 0.4)
        v = recs[9]
        self.assertEqual(v.symref, "devices/vsource")
        self.assertEqual((v.xy, v.rot, v.flip), ((100.0, 30.0), 1, 0))
        self.assertEqual(v.attrs["value"], "pwl(0 \\{a\\} \\{b\\} \\{c\\})")   # braces stay escaped, as in the file
        self.assertEqual(v.name, "V1")
        self.assertEqual(recs[8].attrs, {"lab": "A"})
        self.assertEqual(schfile.dumps(recs), SCH)   # round trip

    def test_sheet_writer_escapes_and_formats(self):
        s = schfile.Sheet()
        s.text("x {y}", 10, 20)
        s.inst("devices/vsource", "V1", 0, 0, rot=1, value="{vos}", savecurrent="false")
        s.lab(5, 5, "A", flip=1)
        s.wire(0, 0, 0, 0)       # zero-length wires are dropped
        out = s.dumps()
        self.assertIn("T {x \\{y\\}} 10 20 0 0 0.25 0.25 {}", out)
        self.assertIn("C {devices/vsource} 0 0 1 0 {name=V1\nvalue=\\{vos\\}\nsavecurrent=false}", out)
        self.assertEqual(out.count("\nN "), 0)
        recs = schfile.parse(out)
        self.assertEqual(recs[-2].attrs["value"], "\\{vos\\}")

    def test_write_sym_pins(self):
        with tempfile.TemporaryDirectory() as d:
            p = schfile.write_sym(os.path.join(d, "c.sym"), "c", [], [("A", "in", -60, 0, "l"), ("Y", "out", 60, 0, "r")], 60, 40)
            sym = geom.load_symbol(p)
            self.assertEqual([(q.name, q.dir, q.x, q.y) for q in sym.pins], [("A", "in", -60.0, 0.0), ("Y", "out", 60.0, 0.0)])
            self.assertEqual(sym.attrs["type"], "subcircuit")


class GeomTests(unittest.TestCase):
    def test_rotation_matches_xschem(self):
        # a vertical two-pin device: p (0,-30), m (0,30)
        self.assertEqual(geom.rotate(0, -30, 1, 0), (30, 0))     # rot 1: p to the right
        self.assertEqual(geom.rotate(0, -30, 3, 0), (-30, 0))    # rot 3: p to the left
        self.assertEqual(geom.rotate(0, -30, 2, 0), (0, 30))
        # a FET gate at (-20, 0): flip 1 mirrors it to the right
        self.assertEqual(geom.rotate(-20, 0, 0, 1), (20, 0))
        self.assertEqual(geom.rotate(-20, 0, 1, 1), (0, 20))
        self.assertEqual(geom.rotate(-20, 0, 3, 0), (0, 20))

    def test_text_bbox_anchor_and_flip(self):
        b = geom.text_bbox("abcd", 100, 50, 0, 0, 0.25)
        self.assertEqual((b[0], b[1]), (100, 50))
        self.assertAlmostEqual(b[2] - b[0], 4 * geom.CHAR_ADVANCE * 0.25)
        f = geom.text_bbox("abcd", 100, 50, 0, 1, 0.25)
        self.assertEqual(f[2], 100)                                 # flip 1: text ends at the anchor
        v = geom.text_bbox("abcd", 100, 50, 1, 0, 0.25)
        self.assertEqual(v[0], 100 - geom.LINE_HEIGHT * 0.25)       # rot 1: vertical, rising from the anchor
        self.assertEqual(v[3], 50 + 4 * geom.CHAR_ADVANCE * 0.25)

    def test_resolve_layouts(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "libA"))
            _touch(os.path.join(d, "libA", "flatcell.sym"))
            os.makedirs(os.path.join(d, "libB", "nestcell", "symbol"))
            _touch(os.path.join(d, "libB", "nestcell", "symbol", "nestcell.sym"))
            self.assertTrue(geom.resolve_symbol("libA/flatcell", [d]).endswith("flatcell.sym"))
            self.assertTrue(geom.resolve_symbol("libB/nestcell", [d]).endswith("symbol/nestcell.sym"))
            self.assertTrue(geom.resolve_symbol("libB/nestcell", [os.path.join(d, "libB")]).endswith("nestcell.sym"))
            self.assertIsNone(geom.resolve_symbol("libC/none", [d]))

    def test_symbol_text_shows_unescaped_value(self):
        with tempfile.TemporaryDirectory() as d:
            lib = _lib_with_src(d)
            recs = schfile.parse("C {lib/src} 0 0 0 0 {name=V1\nvalue=\\{vos\\}}\n")
            boxes = dict(geom.placed_instances(recs, geom.SymbolCache([lib]))[0].text_boxes())
            self.assertIn("{vos}", boxes)                          # as the sheet prints it, braces unescaped
            box = boxes["{vos}"]
            self.assertAlmostEqual(box[2] - box[0], 5 * geom.CHAR_ADVANCE * 0.2)


    def test_template_with_a_quoted_default_is_read_whole(self):
        # sky130's FETs write a calculated default as ad=\\"expr(...)\\" inside the quoted template
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "fet.sym")
            with open(p, "w") as f:
                f.write('v {xschem version=3.4.8RC file_version=1.3}\nK {type=nmos\n'
                        'format="@name @pinlist @model"\n'
                        'template="name=M1\nW=1\nad=\\\\"expr(\'@W * 0.29\')\\\\"\nmodel=nfet\n"\n}\n')
            sym = geom.load_symbol(p)
            self.assertEqual(sym.attrs["type"], "nmos")
            self.assertEqual(sym.template, {"name": "M1", "W": "1", "ad": "expr('@W * 0.29')", "model": "nfet"})


def _touch(path):
    with open(path, "w") as f:
        f.write("v {}\n")


def _lib_with_src(d):
    """A library root holding lib/src.sym: a two-pin box that prints its value."""
    schfile.write_sym(os.path.join(d, "lib", "src.sym"), "src", ["T {@value} 30 -10 0 0 0.2 0.2 {}\n"],
                      [("p", "inout", 0, -40, "t"), ("m", "inout", 0, 40, "b")], 20, 40, title=False)
    return d


def _run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = main(list(argv))
    return rc, out.getvalue()


class CliTests(unittest.TestCase):
    def test_overlaps_without_a_symbol_is_no_verdict(self):
        with tempfile.TemporaryDirectory() as d:
            lib = _lib_with_src(d)
            sch = os.path.join(d, "t.sch")
            with open(sch, "w") as f:
                f.write("C {lib/src} 0 0 0 0 {name=V1\nvalue=1}\nC {lib/absent} 400 0 0 0 {name=V2}\n")
            rc, out = _run("overlaps", sch, "--lib", lib)
            self.assertEqual(rc, 2)
            self.assertIn("INCOMPLETE", out)
            self.assertIn("lib/absent", out)
            self.assertNotIn("no overlaps found", out)
            with open(sch, "w") as f:
                f.write("C {lib/src} 0 0 0 0 {name=V1\nvalue=1}\n")
            rc, out = _run("overlaps", sch, "--lib", lib)
            self.assertEqual(rc, 0)
            self.assertIn("no overlaps found", out)


def _deck(text):
    with tempfile.NamedTemporaryFile("w", suffix=".spice", delete=False) as f:
        f.write(text)
    return netlist.read_deck(f.name)


class NetlistTests(unittest.TestCase):
    def test_read_deck(self):
        d = _deck(OLD)
        self.assertEqual([e.name for e in d.top], ["XM1", "XM2", "V1", "R1", "x1"])
        m1 = d.top[0]
        self.assertEqual((m1.nets, m1.model), (["net1", "G", "VSS", "VSS"], "sky130_fd_pr__nfet_g5v0d10v5"))
        self.assertEqual(m1.params, ["L=1", "W=10", "nf=1", "mult=1"])     # continuation joined
        self.assertEqual((d.top[2].nets, d.top[2].model), (["net2", "G"], "{vos}"))
        self.assertEqual(d.subckts[0].ports, ["A", "B"])
        self.assertEqual(netlist.auto_nets(d.top), ["net1", "net2"])

    def test_a_bench_deck_keeps_simulator_commands_out_of_the_elements(self):
        d = _deck("** sch_path: tb.sch\nx1 a b amp\nV1 a 0 1\n.param k=1\n.control\nsave all\nop\n"
                  "print v(net1)\n.endc\nR1 b 0 1k\n.end\n")
        self.assertEqual([e.name for e in d.top], ["x1", "V1", "R1"])
        self.assertEqual(netlist.auto_nets(d.top), [])
        self.assertIn("print v(net1)", d.directives)

    def test_guard_accepts_renames(self):
        rep = netlist.compare(_deck(OLD), _deck(NEW_RENAMED))
        self.assertTrue(rep.equivalent, rep.text())
        self.assertEqual(rep.mapping["net1"], "d1")
        self.assertEqual(rep.mapping["net2"], "gin")
        self.assertEqual(rep.text(), "EQUIVALENT: 6 element lines compared\n"
                                     "net renames (old -> new): net1->d1, net2->gin")

    def test_guard_reports_only_real_renames(self):
        same = netlist.compare(_deck(OLD), _deck(OLD))
        self.assertEqual(same.text(), "EQUIVALENT: 6 element lines compared")     # unchanged subcircuit nets are not renames
        old = OLD.replace("XS1 A B VDD", "R9 A net7 1k\nXS1 net7 B VDD")           # a local net inside the subcircuit
        rep = netlist.compare(_deck(old), _deck(old.replace("net7", "mid")))
        self.assertTrue(rep.equivalent, rep.text())
        self.assertIn("sub.net7->sub.mid", rep.text())
        self.assertNotIn("sub.a->", rep.text())

    def test_guard_rejects_reorder_and_shorts(self):
        rep = netlist.compare(_deck(OLD), _deck(NEW_REORDERED))
        self.assertFalse(rep.equivalent)
        rep = netlist.compare(_deck(OLD), _deck(NEW_SHORT))
        self.assertFalse(rep.equivalent)
        self.assertTrue(any("already the image" in p or "maps to" in p for p in rep.problems), rep.problems)

    def test_auto_named_report(self):
        d = _deck(NEW_RENAMED)
        self.assertEqual(check.auto_named_nets(d), {})
        self.assertEqual(check.auto_named_nets(_deck(OLD)), {"top": ["net1", "net2"]})


def _lib_with_fet(d):
    """A library root holding lib/nfet.sym (a device with defaults), lib/port.sym (a pin) and
    lib/blk.sym beside its own blk.sch (a subcircuit)."""
    pins = [("d", "inout", 0, -40, "t"), ("s", "inout", 0, 40, "b")]
    lib = os.path.join(d, "lib")
    schfile.write_sym(os.path.join(lib, "nfet.sym"), "nfet", [], pins, 20, 40,
                      template="name=M1 W=1 L=0.5 nf=1 mult=1", sym_type="nmos", title=False)
    schfile.write_sym(os.path.join(lib, "port.sym"), "port", [], pins[:1], 20, 40, template="name=p1 lab=x",
                      sym_type="ipin", title=False)
    schfile.write_sym(os.path.join(lib, "blk.sym"), "blk", [], pins, 20, 40, title=False)
    _touch(os.path.join(lib, "blk.sch"))
    return d


def _fets(*sizes):
    """A Sheet with lib/nfet instances M1, M2, ... carrying the given attribute dicts."""
    s = schfile.Sheet()
    for i, a in enumerate(sizes):
        s.inst("lib/nfet", f"M{i + 1}", 200 * i, 0, attrs=a)
    return s


class GroupTests(unittest.TestCase):
    def test_group_is_written_on_every_member_and_read_back(self):
        s = _fets({"W": "2", "L": "1"}, {"W": "2", "L": "1"}, {"W": "4", "L": "1"})
        order = [ln.split()[1] + ln.split("name=")[1][:2] for ln in s.lines[1:]]
        s.group("pair_in", ["M1", "M2"], "W L")
        s.group("bias_len", ["M1", "M3"], ["L"])
        self.assertEqual(order, [ln.split()[1] + ln.split("name=")[1][:2] for ln in s.lines[1:]])  # nothing moved
        self.assertIn('xgroups="pair_in:W,L bias_len:L"}', s.lines[1])     # two groups: one quoted attribute
        self.assertIn("xgroups=pair_in:W,L}", s.lines[2])
        self.assertIn("xgroups=bias_len:L}", s.lines[3])
        found, loose = groups.read_groups(schfile.parse(s.dumps()))
        self.assertEqual(loose, [])
        self.assertEqual({n: (g.members, g.props) for n, g in found.items()},
                         {"pair_in": (["M1", "M2"], ["W", "L"]), "bias_len": (["M1", "M3"], ["L"])})

    def test_group_refuses_what_the_writer_can_see(self):
        s = _fets({"W": "2", "L": "1"}, {"W": "2.0", "L": "1"}, {"L": "1"})
        s.inst("lib/other", "R1", 600, 0, L="1")
        before = s.dumps()
        for args, word in [(("g", ["M1", "M2"], "W"), "differs as text"),          # 2 and 2.0 are two texts
                           (("g", ["M1", "M3"], "W"), "every member or on none"),
                           (("g", ["M1", "R1"], "L"), "one symbol"),
                           (("g", ["M1"], "L"), "two or more"),
                           (("g", ["M1", "M9"], "L"), "not an instance placed"),
                           (("a.b", ["M1", "M2"], "L"), "group name"),
                           (("g", ["M1", "M2"], "name"), "cannot be forced"),
                           (("g", ["M1", "M2"], ""), "name the properties")]:
            with self.assertRaises(ValueError) as e:
                s.group(*args)
            self.assertIn(word, str(e.exception))
        self.assertEqual(s.dumps(), before)                 # a refused group writes nothing
        s.group("g", ["M1", "M2"], "L")
        with self.assertRaises(ValueError) as e:
            s.group("g", ["M1", "M3"], "L")
        self.assertIn("already exists", str(e.exception))

    def _check(self, d, text):
        sch = os.path.join(d, "t.sch")
        with open(sch, "w") as f:
            f.write(text)
        return _run("groups", sch, "--lib", d)

    def test_groups_command_verdicts(self):
        with tempfile.TemporaryDirectory() as d:
            _lib_with_fet(d)
            ok = _fets({"W": "2"}, {"W": "2"})            # L comes from the symbol's template on both
            ok.group("mirror_n", ["M1", "M2"], "W L nf")
            rc, out = self._check(d, ok.dumps())
            self.assertEqual((rc, out), (0, "1 group(s)\n  mirror_n: M1 M2; forces W L nf; lib/nfet; ok\n"))
            self.assertEqual(self._check(d, _fets({"W": "2"}).dumps()), (0, "no groups\n"))
            # a value edited where groups are not enforced; a default against a written value
            rc, out = self._check(d, ok.dumps().replace("name=M2\nW=2", "name=M2\nW=3\nL=0.6"))
            self.assertEqual(rc, 1)
            self.assertIn("W differs: M1 2, M2 3", out)
            self.assertIn("L differs: M1 0.5, M2 0.6", out)
            # the symbol is not found: the explicit values are still compared, the verdict is withheld
            rc, out = self._check(d, ok.dumps().replace("lib/nfet", "lib/absent"))
            self.assertEqual(rc, 2)
            self.assertIn("INCOMPLETE", out)
            self.assertIn("lib/absent", out)

    def test_groups_command_finds_what_a_file_can_carry(self):
        with tempfile.TemporaryDirectory() as d:
            _lib_with_fet(d)
            text = ("C {lib/port} 0 0 0 0 {name=p1\nxgroups=pins:lab\nlab=a}\n"
                    "C {lib/port} 0 100 0 0 {name=p2\nxgroups=pins:lab\nlab=a}\n"
                    "C {lib/blk} 0 200 0 0 {name=x1\nxgroups=blocks:name}\n"
                    "C {lib/blk} 0 300 0 0 {name=x2\nxgroups=blocks:name}\n"
                    "C {lib/nfet} 0 400 0 0 {name=M1\nxgroups=\"lists:W,L lone:W\"}\n"
                    "C {lib/nfet} 0 500 0 0 {name=M2\nxgroups=lists:W\nxgroups=second:W}\n"
                    "C {lib/nfet} 0 600 0 0 {name=M3\nxgroups=-bad:W}\n"
                    "C {lib/blk} 0 700 0 0 {name=x3\nxgroups=mixed:W}\n"
                    "C {lib/nfet} 0 800 0 0 {name=M4\nxgroups=\"mixed:W nokey:zz\"}\n"
                    "C {lib/nfet} 0 900 0 0 {name=M5\nxgroups=nokey:zz}\n")
            rc, out = self._check(d, text)
            self.assertEqual(rc, 1)
            for want in ["lib/port is not a device (type ipin)",
                         "lib/blk is a subcircuit with its own schematic",
                         "name is xschem's own attribute",
                         "members force different properties: M1 W,L; M2 W",
                         "one member (M1)",
                         "M2 has 2 xgroups attributes",
                         "M3: '-bad' is not a group name",
                         "M4 is lib/nfet, x3 is lib/blk: a group has one symbol",
                         "zz: neither the symbol's template nor any member has it"]:
                self.assertIn(want, out)
            self.assertNotIn("second", out.replace("the first", ""))     # the second attribute's entry is in no group


FAKE_XSCHEM = """#!/bin/sh
# stands in for xschem -n: copies $FAKE_DECK to <-o dir>/<cell>.spice and prints $FAKE_SAYS
while [ $# -gt 1 ]; do [ "$1" = "-o" ] && out=$2; shift; done
cat "$FAKE_DECK" > "$out/$(basename "$1" .sch).spice"
[ -n "$FAKE_SAYS" ] && echo "$FAKE_SAYS"
exit 0
"""


@contextlib.contextmanager
def _env(**kw):
    old = {k: os.environ.get(k) for k in kw}
    os.environ.update({k: v for k, v in kw.items() if v is not None})
    for k, v in kw.items():
        if v is None:
            os.environ.pop(k, None)
    try:
        yield
    finally:
        for k, v in old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


@contextlib.contextmanager
def _cwd(d):
    old = os.getcwd()
    os.chdir(d)
    try:
        yield
    finally:
        os.chdir(old)


class ProjectTests(unittest.TestCase):
    """xsch.ini, the library registry, and the one-call commands."""

    def _project(self, d):
        """A project directory with a registry-only library `lib` (a device with defaults)."""
        _lib_with_fet(d)
        with open(os.path.join(d, "library.defs"), "w") as f:
            f.write("# registry\nDEFINE gone nowhere\nDEFINE lib elsewhere\nDEFINE lib lib\n")     # the last one wins
        fake = os.path.join(d, "fake_xschem")
        with open(fake, "w") as f:
            f.write(FAKE_XSCHEM)
        os.chmod(fake, os.stat(fake).st_mode | stat.S_IXUSR)
        with open(os.path.join(d, "xsch.ini"), "w") as f:
            f.write("[xsch]\nxschem = fake_xschem\ndefs =\n    library.defs\noutdir = out\n")
        deck = os.path.join(d, "deck.spice")
        with open(deck, "w") as f:
            f.write("** sch_path: t.sch\nM1 d g s b nfet W=2\nM2 d2 g s b nfet W=2\n.end\n")
        return deck

    def test_settings_and_registry(self):
        with tempfile.TemporaryDirectory() as d:
            d = os.path.realpath(d)
            self._project(d)
            os.makedirs(os.path.join(d, "deep", "er"))
            with _env(XSCH_CONFIG=None, XSCH_T=os.path.join(d, "lib")):
                cfg = config.load(os.path.join(d, "deep", "er"))            # found in a parent directory
                self.assertEqual((cfg.path, cfg.xschem, cfg.outdir, cfg.rcfile),
                                 (os.path.join(d, "xsch.ini"), os.path.join(d, "fake_xschem"), os.path.join(d, "out"), None))
                reg = config.read_defs(cfg.defs + [os.path.join(d, "absent.defs")])
                self.assertEqual(reg, {"gone": os.path.join(d, "nowhere"), "lib": os.path.join(d, "lib")})
                with open(os.path.join(d, "v.defs"), "w") as f:
                    f.write("DEFINE byvar ${XSCH_T}\nDEFINE home ~/x\n")
                reg = config.read_defs([os.path.join(d, "v.defs")])
                self.assertEqual(reg, {"byvar": os.path.join(d, "lib"), "home": os.path.expanduser("~/x")})
            # the registry alone finds a symbol, with no library root given
            self.assertEqual(geom.resolve_symbol("lib/nfet", [], {"lib": os.path.join(d, "lib")}),
                             os.path.join(d, "lib", "nfet.sym"))
            self.assertIsNone(geom.resolve_symbol("lib/nfet", [], {}))

    def test_init_writes_a_working_project_and_keeps_what_exists(self):
        with tempfile.TemporaryDirectory() as d:
            d = os.path.realpath(d)
            xc = os.path.join(d, "xc")
            _touch_p(os.path.join(xc, "src", "xschem"))
            with self.assertRaises(FileNotFoundError):                       # no such workarea yet
                config.init_project(os.path.join(d, "p"), xc, "sky130A")
            _touch_p(os.path.join(xc, "sky130A", "xschem_libs", "library.defs"))
            os.makedirs(os.path.join(xc, "sky130A", "models", "tech"))
            with open(os.path.join(xc, "sky130A", "cadence_style_rc"), "w") as f:      # the workarea's launch rc
                f.write("set _ws [file dirname [info script]]\nset ::PDK_MODELS  [file join $_ws models tech]\n"
                        "set ::ABSENT [file join $_ws nowhere]\nset other [file join $_ws models]\n")
            with _cwd(d), _env(XSCH_CONFIG=None):
                rc, out = _run("init", "--xschem-claude", xc, "--dir", "p", "--lib", "my=lib/my")
            self.assertEqual(rc, 0)
            self.assertEqual(out.count("written"), 3)
            with _env(XSCH_CONFIG=None):
                cfg = config.load(os.path.join(d, "p"))
            self.assertEqual(cfg.xschem, os.path.join(xc, "src", "xschem"))
            self.assertEqual(cfg.rcfile, os.path.join(d, "p", "xschemrc"))
            self.assertEqual(config.read_defs(cfg.defs), {"my": os.path.join(d, "p", "lib", "my")})
            self.assertTrue(os.path.isdir(os.path.join(d, "p", "lib", "my")))
            with open(os.path.join(d, "p", "xschemrc")) as f:       # a bench's netlist names the model directory
                rc_text = f.read()
            self.assertIn("set ::PDK_MODELS {" + os.path.join(xc, "sky130A", "models", "tech") + "}", rc_text)
            self.assertNotIn("ABSENT", rc_text)
            self.assertEqual(config.workarea_paths(xc, "no_such_workarea"), [])
            with open(os.path.join(d, "p", "xschemrc"), "a") as f:
                f.write("# mine\n")
            self.assertEqual([w for _, w in config.init_project(os.path.join(d, "p"), xc)], ["kept"] * 3)
            with open(os.path.join(d, "p", "xschemrc")) as f:
                self.assertIn("# mine", f.read())

    def test_verify_reports_each_step_once(self):
        with tempfile.TemporaryDirectory() as d:
            d = os.path.realpath(d)
            deck = self._project(d)
            good = _fets({"W": "2"}, {"W": "2"})
            good.group("pair_in", ["M1", "M2"], "W L")
            with open(os.path.join(d, "t.sch"), "w") as f:
                f.write(good.dumps())
            with _cwd(d), _env(XSCH_CONFIG=None, XSCHEM=None, FAKE_DECK=deck, FAKE_SAYS=None):
                rc, out = _run("verify", "t.sch", "--no-render")
                self.assertEqual(out, "netlist   ok    out/t.spice, 2 device lines\nautonets  ok\noverlaps  none\n"
                                      "groups    ok    1 group(s)\nPASS\n")
                self.assertEqual(rc, 0)
                rc, out = _run("verify", "t.sch", "--no-render", "--against", deck)
                self.assertIn("guard     ok    EQUIVALENT: 2 element lines compared", out)
                # an auto-named net, a symbol xschem did not find, a group edited apart: three failures, all named
                with open(deck, "w") as f:
                    f.write("M1 d net3 s b nfet W=2\nM2 d2 net3 s b nfet W=3\n.end\n")
                with open(os.path.join(d, "t.sch"), "w") as f:
                    f.write(good.dumps().replace("name=M2\nW=2", "name=M2\nW=3"))
                with _env(FAKE_SAYS="Symbol not found: lib/thing IS MISSING"):
                    rc, out = _run("verify", "t.sch", "--no-render")
                self.assertEqual(rc, 1)
                for want in ["netlist   FAIL", "IS MISSING", "autonets  FAIL", "top: net3", "groups    FAIL",
                             "pair_in: W differs: M1 2, M2 3", "FAIL: netlist, autonets, groups"]:
                    self.assertIn(want, out)
                self.assertNotIn("PASS", out)
                # a symbol the kit cannot find: no verdict
                with open(os.path.join(d, "t.sch"), "w") as f:
                    f.write(good.dumps().replace("lib/nfet", "lib/absent"))
                with open(deck, "w") as f:
                    f.write("M1 d g s b nfet W=2\n.end\n")
                rc, out = _run("verify", "t.sch", "--no-render")
                self.assertEqual(rc, 2)
                self.assertIn("INCOMPLETE", out)
                self.assertNotIn("PASS", out)

    def test_run_symbol_and_conventions(self):
        with tempfile.TemporaryDirectory() as d:
            d = os.path.realpath(d)
            self._project(d)
            with open(os.path.join(d, "gen.py"), "w") as f:
                f.write("import sys\nfrom xsch.schfile import Sheet\ns = Sheet()\n"
                        "s.inst('lib/nfet', 'M1', 0, 0)\ns.write(sys.argv[1])\nprint('wrote', sys.argv[1])\n")
            argv = list(sys.argv)
            with _cwd(d), _env(XSCH_CONFIG=None):
                rc, out = _run("run", "gen.py", "made.sch")
                self.assertEqual((rc, out), (0, "wrote made.sch\n"))
                self.assertTrue(os.path.isfile("made.sch"))
                rc, out = _run("symbol", "lib/nfet")                          # found through the registry in xsch.ini
            sys.argv = argv
            self.assertEqual(rc, 0)
            self.assertIn("lib/nfet  type nmos  ", out)
            self.assertIn("pins: d inout (0,-40)  s inout (0,40)", out)
            self.assertIn("template: name=M1 W=1 L=0.5 nf=1 mult=1", out)
        rc, out = _run("conventions")
        self.assertEqual(rc, 0)
        self.assertIn("Before calling a drawing done", out)
        rc, out = _run("conventions", "testbench")
        self.assertTrue(out.startswith("## Testbench sheet"))
        self.assertEqual(out.count("\n## "), 0)                             # one section, not the document


def _touch_p(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    _touch(path)


# ---------------------------------------------------------------------------------- the placer
def _sym(path, sym_type, pins, template="name=X1"):
    """A symbol file: a 40 x 60 body and the pins [(name, x, y)]."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    body = "".join(f"B 5 {x - 2.5} {y - 2.5} {x + 2.5} {y + 2.5} {{name={n} dir=inout}}\n" for n, x, y in pins)
    with open(path, "w") as f:
        f.write("v {xschem version=3.4.8RC file_version=1.3}\nG {}\n"
                f'K {{type={sym_type}\nformat="@name @pinlist"\ntemplate="{template}"}}\n'
                "V {}\nS {}\nF {}\nE {}\nL 4 -20 -30 20 30 {}\n" + body)


def _place_lib(d):
    """What a placed sheet refers to: the label and pin symbols, two FETs, ideal elements, a block."""
    for name, t in (("lab_pin", "label"), ("lab_wire", "label"), ("ipin", "ipin"), ("opin", "opin"), ("iopin", "iopin")):
        _sym(os.path.join(d, "devices", name + ".sym"), t, [("p", 0, 0)], "name=p1 lab=x")
    _sym(os.path.join(d, "pdk", "nfet.sym"), "nmos", [("D", 20, -30), ("G", -20, 0), ("S", 20, 30)], "name=M1 W=1 L=1")
    _sym(os.path.join(d, "pdk", "pfet.sym"), "pmos", [("S", 20, -30), ("G", -20, 0), ("D", 20, 30)], "name=M1 W=1 L=1")
    for name, pins in (("res", ("P", "M")), ("capa", ("p", "m")), ("vsource", ("p", "m"))):
        _sym(os.path.join(d, "devices", name + ".sym"), name, [(pins[0], 0, -30), (pins[1], 0, 30)], "name=R1 value=1")
    _sym(os.path.join(d, "pdk", "sw.sym"), "subcircuit", [("A", -40, 0), ("B", 40, 0)])
    return geom.SymbolCache([d])


class FakePdk:
    KINDS = {"n": "d g s", "p": "d g s"}

    @staticmethod
    def device(kind, nets, par, vdd, vss):
        return dict(symref=f"pdk/{kind}fet", nets=dict(zip("DGS", nets)), attrs=dict(par), leads=("D", "S"),
                    ctl="G", hang=kind == "p")


OTA = """
    MP1 p d1   d1  VDD  W=2 L=1
    MP2 p OUT  d1  VDD  W=2 L=1
    M1  n d1   INP tail W=4 L=1
    M2  n OUT  INN tail W=4 L=1
    MN1 n tail IB  VSS  W=2 L=2
    MN0 n IB   IB  VSS  W=2 L=2
"""


def _ota(cache, columns="MN0 | MP1 M1 | MN1 | MP2 M2"):
    c = place.Cell("ota", FakePdk, cache=cache)
    c.ports(inp="INP INN IB", out="OUT")
    c.devices(OTA)
    c.columns(columns)
    return c


def _wire_between(sheet, a, b):
    recs = schfile.parse(sheet.dumps())
    return any(tuple(r.coords) in ((*a, *b), (*b, *a)) for r in schfile.wires(recs))


class ConnectTests(unittest.TestCase):
    def test_a_crossing_does_not_join_and_a_t_does(self):
        with tempfile.TemporaryDirectory() as d:
            cache = _place_lib(d)
            s = schfile.Sheet()
            s.inst("devices/res", "R1", 0, 0)                 # P (0,-30), M (0,30)
            s.inst("devices/res", "R2", 200, 0)
            s.wire(0, -30, 0, -100)                           # up from R1.P
            s.wire(-100, -60, 300, -60)                       # crosses it: no end on the other wire
            s.wire(200, -30, 200, -60)                        # R2.P ends on the crossing wire: a T
            s.lab(300, -60, "a", flip=1)
            s.wire(0, 30, 0, 60)
            s.wire(200, 30, 200, 60)
            s.lab(0, 60, "b")
            s.lab(200, 60, "b")                               # one name, two wires: one net
            got = connect.extract(schfile.parse(s.dumps()), cache)
            self.assertNotEqual(got.net[("R1", "P")], got.net[("R2", "P")])
            self.assertEqual(got.net[("R1", "M")], got.net[("R2", "M")])
            want = {("R1", "P"): "x", ("R2", "P"): "a", ("R1", "M"): "b", ("R2", "M"): "b"}
            self.assertEqual(connect.differences(got, want), {"x": "has no name on the sheet (xschem would call it net<N>)"})
            want[("R1", "P")] = "a"                           # described as one net, drawn as two
            self.assertIn("open", connect.differences(got, want)["a"])
            want.update({("R1", "P"): "x", ("R2", "M"): "c"})  # described as two, drawn as one
            self.assertEqual(connect.differences(got, want)["c"], "joined to b")


class PlaceTests(unittest.TestCase):
    def test_an_ota_is_drawn_the_way_the_conventions_draw_it(self):
        with tempfile.TemporaryDirectory() as d:
            c = _ota(_place_lib(d))
            sheet = c.build()
            self.assertEqual(c.by_label, {})                  # every net is a wire
            dev = c.devs
            # rows: the mirror hangs from VDD, the pair stands one row above the tail device
            self.assertEqual(dev["MP1"].y, dev["MP2"].y)
            self.assertEqual(dev["M1"].y, dev["M2"].y)
            self.assertEqual(dev["MN0"].y, dev["MN1"].y)
            self.assertLess(dev["MP1"].y, dev["M1"].y)
            self.assertLess(dev["M1"].y, dev["MN1"].y)
            # a current is one vertical line: the mirror device stands over the pair device
            self.assertEqual(c.xy("MP1", "D")[0], c.xy("M1", "D")[0])
            # the pair's gates look outward, the mirror's face each other on one straight bus
            self.assertLess(c.xy("M1", "G")[0], c.xy("M1", "D")[0])
            self.assertGreater(c.xy("M2", "G")[0], c.xy("M2", "D")[0])
            self.assertGreater(c.xy("MP1", "G")[0], c.xy("MP1", "D")[0])
            self.assertLess(c.xy("MP2", "G")[0], c.xy("MP2", "D")[0])
            self.assertTrue(_wire_between(sheet, c.xy("MP1", "G"), c.xy("MP2", "G")))
            # an input runs straight into its gate: the pin at the end of the 40-unit stub
            recs = schfile.parse(sheet.dumps())
            pin = next(r for r in schfile.instances(recs) if r.attrs.get("lab") == "INP")
            gx, gy = c.xy("M1", "G")
            self.assertEqual((pin.symref, pin.xy), ("devices/ipin", (gx - 40, gy)))
            # instances in the order described, which is the netlist order
            names = [r.name for r in schfile.instances(recs) if r.symref.startswith("pdk/")]
            self.assertEqual(names, ["MP1", "MP2", "M1", "M2", "MN1", "MN0"])
            # the drawing is the circuit, read back without xschem
            want = {(n, p): net for n, dv in dev.items() for p, net in dv.nets.items()}
            self.assertEqual(connect.differences(connect.extract(recs, c.cache), want), {})

    def test_a_bias_net_goes_by_label_and_the_diode_keeps_its_short(self):
        with tempfile.TemporaryDirectory() as d:
            c = _ota(_place_lib(d))
            c.bias("IB")
            c.currents(MP1="5 uA", MN9="1 uA")
            sheet = c.build()
            self.assertEqual(c.by_label, {"IB": "bias"})
            recs = schfile.parse(sheet.dumps())
            labs = [r for r in schfile.instances(recs) if r.attrs.get("lab") == "IB"]
            self.assertEqual(sorted(r.symref for r in labs), ["devices/ipin", "devices/lab_pin"])
            lab = next(r for r in labs if r.symref == "devices/lab_pin")      # on MN1's gate, 40 units out
            self.assertEqual(lab.xy, (c.xy("MN1", "G")[0] - 40, c.xy("MN1", "G")[1]))
            self.assertLess(c.xy("MN0", "G")[0], c.xy("MN0", "D")[0])          # same way round as MN1
            rep = "\n".join(c.report())
            self.assertIn("8 nets, 7 wired, 1 by label", rep)
            self.assertIn("by label: IB (bias)", rep)
            self.assertIn("no leg current given for: MP2 MN1 MN0", rep)
            self.assertIn("on no rail: MN9", rep)
            self.assertEqual(sum(r.text == "5 uA" for r in schfile.texts(recs)), 1)

    def test_a_source_in_a_gate_path_and_a_chain_between_two_nets_lie_down(self):
        with tempfile.TemporaryDirectory() as d:
            c = place.Cell("two_stage", FakePdk, cache=_place_lib(d))
            c.ports(inp="INP INN IB", out="OUT")
            c.devices(OTA.replace("OUT", "o1").replace("INP tail", "g1 tail") + """
                MP3 p OUT o1 VDD W=2 L=1
                MN2 n OUT IB VSS W=2 L=2
                VOS V g1 INP value=0
                Rz  R o1 nz  value=1k
                Cc  C nz OUT value=1p
            """)
            c.columns("MN0 | MP1 M1 | MN1 | MP2 M2 | MP3 MN2")       # VOS, Rz and Cc are left out
            c.bias("IB")
            sheet = c.build()
            self.assertEqual(c.by_label, {"IB": "bias"})
            dev = c.devs
            self.assertEqual(dev["VOS"].y, c.xy("M1", "G")[1])        # on the gate's line
            self.assertLess(dev["VOS"].x, c.xy("M1", "G")[0])         # outside the gate
            self.assertIn(dev["VOS"].rot, (1, 3))
            self.assertEqual(c.xy("VOS", "p"), (c.xy("M1", "G")[0] - 20, c.xy("M1", "G")[1]))
            self.assertEqual(dev["Rz"].y, dev["Cc"].y)                # one line between o1 and OUT
            self.assertLess(c.xy("MP2", "D")[0], dev["Rz"].x)
            self.assertLess(dev["Rz"].x, dev["Cc"].x)
            self.assertLess(dev["Cc"].x, c.xy("MP3", "D")[0])
            self.assertLess(dev["MP2"].y, dev["Rz"].y)                # in the channel under the mirror
            self.assertLess(dev["Rz"].y, dev["M2"].y)
            names = [r.name for r in schfile.instances(schfile.parse(sheet.dumps()))
                     if r.symref.split("/")[1] in ("nfet", "pfet", "res", "capa", "vsource")]
            self.assertEqual(names, list(dev))

    def test_what_no_trunk_reaches_gets_a_label_and_the_circuit_stays_right(self):
        with tempfile.TemporaryDirectory() as d:
            c = place.Cell("far", FakePdk, cache=_place_lib(d))
            c.devices("""
                MP1 p x   en  VDD W=1 L=1
                MN1 n x   en  y   W=1 L=1
                MN2 n y   en  VSS W=1 L=1
                MN3 n VDD x   z   W=1 L=1
                MN4 n z   y   VSS W=1 L=1
            """)
            c.block("x1", "pdk/sw", {"A": "x", "B": "z"})
            c.ports(inp="en", out="z")
            c.columns("MP1 MN1 MN2 | x1 | MN3 MN4")
            sheet = c.build()                                         # does not raise: the drawing checked
            self.assertIn("en", c.by_label)                           # three gates in three rows: no one channel
            self.assertEqual(c.by_label["x"], "x1.A on a block")      # the block's pin goes by label; the rest is wired
            self.assertEqual(c.by_label["z"], "x1.B on a block")
            recs = schfile.parse(sheet.dumps())
            box = next(r for r in schfile.instances(recs) if r.name == "x1")
            for w in schfile.wires(recs):                             # no wire runs through the block
                x1, y1, x2, y2 = w.coords
                self.assertFalse(min(x1, x2) < box.xy[0] + 20 and max(x1, x2) > box.xy[0] - 20
                                 and min(y1, y2) < box.xy[1] + 30 and max(y1, y2) > box.xy[1] - 30, w.coords)

    def test_a_description_that_cannot_be_placed_says_why(self):
        with tempfile.TemporaryDirectory() as d:
            cache = _place_lib(d)
            for columns, said in (("MN0 | MP1 M1 | MN1 | MP2", "no column for M2"),
                                  ("MN0 | MP1 M1 | MN1 | MP2 M2 M9", "M9 is not a device"),
                                  ("MN0 MN1 | MP1 M1 | MP2 M2", "MN0 is named above MN1 in its column"),
                                  ("MN0 | MP1 MN1 M1 | MP2 M2", "contradicts the connections")):
                with self.assertRaises(place.PlaceError) as e:
                    _ota(cache, columns).build()
                self.assertIn(said, str(e.exception), columns)
            c = place.Cell("bad", FakePdk, cache=cache)
            with self.assertRaises(place.PlaceError) as e:
                c.devices("M1 q a b c")
            self.assertIn("unknown kind 'q'; known: n p C I L R V", str(e.exception))
            with self.assertRaises(place.PlaceError) as e:
                c.devices('V1 V a b value="dc 1')
            self.assertIn("No closing quotation", str(e.exception))
            c.devices('V1 V a b value="dc 1 ac 1"   # a value with spaces is quoted')
            self.assertEqual(c.devs["V1"].attrs, {"value": "dc 1 ac 1"})
            c.dev("M1", "pdk/absent", {"D": "a"})
            c.columns("M1")
            with self.assertRaises(place.PlaceError) as e:
                c.build()
            self.assertIn("symbol pdk/absent not found", str(e.exception))

    def test_write_keeps_a_symbol_that_exists_and_run_reports_in_one_line(self):
        with tempfile.TemporaryDirectory() as d:
            c = _ota(_place_lib(d))
            lib = os.path.join(d, "out")
            out = c.write(lib)
            self.assertIn(os.path.relpath(os.path.join(lib, "ota.sch")), out)
            self.assertIn(os.path.relpath(os.path.join(lib, "ota.sym")), out)
            self.assertIn("the drawing's connectivity is the description's", out)
            sym = geom.load_symbol(os.path.join(lib, "ota.sym"))
            self.assertEqual(sorted(p.name for p in sym.pins), ["IB", "INN", "INP", "OUT", "VDD", "VSS"])
            with open(os.path.join(lib, "ota.sym"), "a") as f:
                f.write("T {kept} 0 0 0 0 0.2 0.2 {}\n")
            self.assertNotIn("ota.sym", c.write(lib))                  # a redraw keeps the symbol its parents use
            with open(os.path.join(lib, "ota.sym")) as f:
                self.assertIn("{kept}", f.read())
            gen = os.path.join(d, "gen.py")
            with open(gen, "w") as f:
                f.write("from xsch import place\nc = place.Cell('x')\nc.build()\n")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc, _ = _run("run", gen)
            self.assertEqual((rc, err.getvalue()), (1, "cannot place: no floorplan: call columns() with the devices of each column\n"))


if __name__ == "__main__":
    unittest.main()


def _bench_lib(d):
    """The placer's library plus what a bench refers to: ground, more ideal elements, a code block,
    a single-ended amplifier (INP INN left, OUT right, VDD top, IB VSS bottom) and a fully
    differential one with a clock at either side of its supply pin and two bias pins side by side."""
    _place_lib(d)
    _sym(os.path.join(d, "devices", "gnd.sym"), "label", [("p", 0, 0)], "name=l1 lab=0")
    for name in ("isource", "ind"):
        _sym(os.path.join(d, "devices", name + ".sym"), name, [("p", 0, -30), ("m", 0, 30)], "name=I1 value=1")
    _sym(os.path.join(d, "devices", "code_shown.sym"), "netlist_commands", [], "name=s1 only_toplevel=false value=x")
    _sym(os.path.join(d, "lib", "amp.sym"), "subcircuit",
         [("INP", -100, -20), ("INN", -100, 20), ("OUT", 100, 0), ("VDD", 0, -80), ("IB", -20, 80), ("VSS", 20, 80)])
    _sym(os.path.join(d, "lib", "amp_l.sym"), "subcircuit",      # the same with its bias pin at the left
         [("INP", -100, -20), ("INN", -100, 20), ("IB", -100, 60), ("OUT", 100, 0), ("VDD", 0, -80), ("VSS", 0, 80)])
    _sym(os.path.join(d, "lib", "fd.sym"), "subcircuit",
         [("INP", -140, -40), ("INN", -140, 40), ("OUTN", 140, -40), ("OUTP", 140, 40), ("VDD", 0, -120),
          ("CKB", -60, -120), ("CK", 60, -120), ("VB1", -100, 120), ("VB2", -80, 120), ("VSS", 100, 120)])
    return geom.SymbolCache([d])


SUPPLY = """
    VSUP V VDD 0        value={vsup}
    VDUT V VDD VDD_DUT  value=0
    IB   I VDD IB       value={ib}
"""


def _labels(sheet):
    return sorted(r.attrs["lab"] for r in schfile.instances(schfile.parse(sheet.dumps()))
                  if r.symref in ("devices/lab_pin", "devices/lab_wire"))


class BenchTests(unittest.TestCase):
    def test_a_unity_gain_bench_is_drawn_the_way_the_conventions_draw_it(self):
        with tempfile.TemporaryDirectory() as d:
            b = bench.Bench("tb", cache=_bench_lib(d))
            b.dut("x1", "lib/amp", INN="OUT", VDD="VDD_DUT", VSS="0")
            b.devices(SUPPLY + """
                VIN  V INP 0   value="dc {vcm} ac 1"
                CL   C OUT 0   value={cl}
            """)
            b.params(vsup=5, cl="2p")
            b.code("SIM", ".op")
            sheet = b.build()
            recs = schfile.parse(sheet.dumps())
            self.assertEqual(b.zone, {"VDUT": "meter", "VSUP": "supply", "IB": "supply", "VIN": "stimulus", "CL": "load"})
            self.assertEqual(b.report(), [
                "placed 5 elements around x1 (lib/amp): supply VSUP IB; meter VDUT; stimulus VIN; load CL; "
                "loop: a wire on OUT",
                "5 nets, 5 wired, 0 by label; the drawing's connectivity is the description's"])
            # the meter stands on the supply pin, in one row with the supplies, which are at the left;
            # the stimulus between them and the DUT, the load at the right
            dev = b.devs
            self.assertEqual(b.xy("VDUT", "m")[0], b.xy("x1", "VDD")[0])
            self.assertLess(b.xy("VDUT", "m")[1], b.xy("x1", "VDD")[1])
            self.assertEqual({dev[n].y for n in ("VSUP", "IB", "VDUT")}, {dev["VDUT"].y})
            self.assertLess(dev["VSUP"].x, dev["IB"].x)
            self.assertLess(dev["IB"].x, dev["VIN"].x)
            self.assertLess(dev["VIN"].x, -100)
            self.assertGreater(dev["CL"].x, 100)
            # every net carries its name once, ground is a symbol under each lead that goes there
            self.assertEqual(_labels(sheet), ["IB", "INP", "OUT", "VDD", "VDD_DUT"])
            gnds = [r for r in schfile.instances(recs) if r.symref == "devices/gnd"]
            self.assertEqual([r.attrs["lab"] for r in gnds], ["0"] * 4)       # VSUP, VIN, CL and the DUT's VSS
            # the feedback is one wire around the bottom, under the DUT from one side to the other
            under = [r.coords for r in schfile.wires(recs) if r.coords[1] == r.coords[3] > 80
                     and min(r.coords[0], r.coords[2]) < -100 and max(r.coords[0], r.coords[2]) > 100]
            self.assertEqual(len(under), 1)
            # instances in the order described, values as written
            names = [r.name for r in schfile.instances(recs) if r.symref not in
                     ("devices/gnd", "devices/lab_pin", "devices/lab_wire")]
            self.assertEqual(names, ["x1", "VSUP", "VDUT", "IB", "VIN", "CL", "PARAMS", "SIM"])
            self.assertEqual(dev["VIN"].attrs["value"], "dc {vcm} ac 1")
            self.assertEqual(dev["PARAMS"].attrs["value"], ".param vsup=5\n.param cl=2p")
            out = b.write(os.path.join(d, "lib"))
            self.assertTrue(out.startswith("wrote "))
            self.assertEqual(sorted(f for f in os.listdir(os.path.join(d, "lib")) if f.startswith("tb.")), ["tb.sch"])

    def test_a_bias_source_for_a_left_pin_stands_with_the_supplies_and_is_wired_below(self):
        with tempfile.TemporaryDirectory() as d:
            b = bench.Bench("tb", cache=_bench_lib(d))
            b.dut("x1", "lib/amp_l", INN="OUT", VSS="0")
            b.devices("""
                VSUP V VDD 0   value=5
                IB   I VDD IB  value=1u
                VIN  V INP 0   value=1
            """)
            recs = schfile.parse(b.build().dumps())
            self.assertEqual(b.zone, {"VSUP": "supply", "IB": "supply", "VIN": "stimulus"})
            self.assertEqual(b.by_label, {})
            self.assertEqual(b.devs["IB"].y, b.devs["VSUP"].y)
            # its lower lead goes down, under the stimulus and the DUT's bottom, and up into the pin's line
            below = [r.coords for r in schfile.wires(recs) if r.coords[1] == r.coords[3] > 80
                     and min(r.coords[0], r.coords[2]) == b.devs["IB"].x]
            self.assertEqual(len(below), 1)
            self.assertTrue(b.devs["VIN"].x < max(below[0][0], below[0][2]) < -100)
            self.assertGreater(below[0][1], b.xy("VIN", "m")[1])

    def test_a_series_element_lies_on_its_line_and_feedback_elements_on_the_loop(self):
        with tempfile.TemporaryDirectory() as d:
            b = bench.Bench("tb", cache=_bench_lib(d))
            b.dut("x1", "lib/amp", VDD="VDD_DUT", VSS="0")
            b.devices(SUPPLY + """
                VCM V INP 0   value=1
                VIN V VIN 0   value=1
                R1  R VIN INN value=10k
                RF  R OUT INN value=100k
                CF  C OUT INN value=1p
                CL  C OUT 0   value=1p
            """)
            b.build()
            self.assertEqual({n: z for n, z in b.zone.items() if z in ("series", "loop", "stimulus")},
                             {"R1": "series", "RF": "loop", "CF": "loop", "VCM": "stimulus", "VIN": "stimulus"})
            self.assertEqual(b.by_label, {})
            dev = b.devs
            self.assertIn(dev["R1"].rot, (1, 3))                              # lying on the INN line
            self.assertEqual(b.xy("R1", "P")[1], b.xy("x1", "INN")[1])
            self.assertEqual(sorted((dev["VIN"].x, dev["R1"].x, -100)), [dev["VIN"].x, dev["R1"].x, -100])
            for name in ("RF", "CF"):                                         # under the DUT, one below the other
                self.assertIn(dev[name].rot, (1, 3))
                self.assertGreater(dev[name].y, 80)
                self.assertTrue(-100 < dev[name].x < 100)
            self.assertLess(dev["RF"].y, dev["CF"].y)
            self.assertEqual(_labels(b.sheet), ["IB", "INN", "INP", "OUT", "VDD", "VDD_DUT", "VIN"])

    def test_a_differential_bench_joins_what_two_lines_share_and_rows_the_bias_sources(self):
        with tempfile.TemporaryDirectory() as d:
            b = bench.Bench("tb", cache=_bench_lib(d))
            b.dut("x1", "lib/fd", VDD="VDD_DUT", VSS="0")
            b.devices("""
                VSUP V VDD 0        value=5
                VDUT V VDD VDD_DUT  value=0
                VCK  V CK 0         value=1
                VCKB V CKB 0        value=1
                VB1  V VB1 0        value=1
                VB2  V VB2 0        value=1
                VP   V INP VCM      value=1
                VN   V INN VCM      value=1
                VCM  V VCM 0        value=1
                RP   R OUTP ocm     value=1
                RN   R OUTN ocm     value=1
                CLP  C OUTP 0       value=1
            """)
            b.build()
            dev = b.devs
            self.assertEqual(b.zone, {"VDUT": "meter", "VSUP": "supply", "VCK": "supply", "VCKB": "supply",
                                      "VB1": "bias", "VB2": "bias",
                                      "VP": "stimulus", "VN": "stimulus", "VCM": "stimulus",
                                      "RP": "load", "RN": "load", "CLP": "load"})
            # the common-mode source stands under the outer of the two input sources, on the wire that joins them
            self.assertEqual(dev["VCM"].x, dev["VP"].x)
            self.assertLess(dev["VP"].x, dev["VN"].x)
            self.assertGreater(dev["VCM"].y, dev["VP"].y)
            # two bias sources on neighbouring pins cannot both stand under them: a row, in the pins' order
            self.assertEqual(dev["VB1"].y, dev["VB2"].y)
            self.assertGreater(dev["VB1"].y, 120)
            self.assertLess(dev["VB1"].x, dev["VB2"].x)
            self.assertLess(dev["VB2"].x, -140)
            # pins at either side of the metered supply pin: the meter's name keeps its room, and the wire
            # that would run through it becomes a label; the other pin is wired over the top
            self.assertEqual(b.by_label, {"CK": "x1.CK VCK.p"})
            self.assertEqual(_labels(b.sheet), ["CK", "CK", "CKB", "INN", "INP", "OUTN", "OUTP", "VB1", "VB2", "VCM",
                                                "VDD", "VDD_DUT", "ocm"])
            self.assertEqual(b.report()[1:], ["12 nets, 11 wired, 1 by label; the drawing's connectivity is the "
                                              "description's", "by label: CK (x1.CK VCK.p)"])

    def test_what_fits_no_place_stands_aside_and_a_net_can_be_forced_to_labels(self):
        with tempfile.TemporaryDirectory() as d:
            cache = _bench_lib(d)
            b = bench.Bench("tb", cache=cache)
            b.dut("x1", "lib/amp", INN="OUT", VSS="0")
            b.devices("""
                VSUP V VDD 0  value=5
                IB   I IB 0   value=1u
                VIN  V INP 0  value=1
                RL   R VDD OUT value=1k
                RX   R na nb  value=1
                x2   R nb 0   value=1
            """)
            b.block("x3", "pdk/sw", {"A": "na", "B": "OUT"})
            b.build()
            self.assertEqual(b.zone, {"IB": "bias", "VSUP": "supply", "RL": "load", "VIN": "stimulus",
                                      "RX": "aside", "x2": "aside", "x3": "aside"})
            self.assertGreater(b.devs["IB"].y, 80)                            # alone under its pin, on ground
            self.assertEqual(b.xy("IB", "p")[0], b.xy("x1", "IB")[0])
            self.assertLess(b.devs["RL"].y, 0)                                # a pull-up stands over the line
            self.assertEqual(b.by_label, {"VDD": "RL.P", "na": "RX.P x3.A", "nb": "RX.M x2.P", "OUT": "x3.B"})
            self.assertIn("aside: no place of the template fits these; every lead has a label", b.report())
            # any net can go by label instead, and the drawing is still the circuit described
            expected = {(dv.name, p): n for dv in b.devs.values() for p, n in dv.nets.items()}
            sheet = b._draw({"OUT": "asked"})
            self.assertEqual(connect.differences(connect.extract(schfile.parse(sheet.dumps()), cache), expected), {})
            self.assertTrue(b.by_label["OUT"].startswith("asked: "))

    def test_a_bench_that_cannot_be_drawn_says_why(self):
        with tempfile.TemporaryDirectory() as d:
            cache = _bench_lib(d)
            b = bench.Bench("tb", cache=cache)
            b.devices("V1 V a 0 value=1")
            with self.assertRaises(place.PlaceError) as e:
                b.build()
            self.assertIn("no DUT: call dut(name, symbol, PIN=net, ...)", str(e.exception))
            b.dut("x1", "lib/amp", NOPE="a")
            with self.assertRaises(place.PlaceError) as e:
                b.build()
            self.assertIn("x1: lib/amp has no pin NOPE; its pins are INP INN OUT VDD IB VSS", str(e.exception))
            with self.assertRaises(place.PlaceError) as e:
                b.dut("x9", "lib/amp")
            self.assertIn("the DUT is x1 already", str(e.exception))
            with self.assertRaises(place.PlaceError) as e:
                b.corner("tt")
            self.assertIn("no PDK module that names a corner symbol", str(e.exception))

    def test_a_ground_symbol_carries_its_net_name(self):
        s = schfile.Sheet(header="")
        s.gnd(10, 20)
        s.gnd(30, 20, "GND")
        self.assertEqual(s.dumps(), "C {devices/gnd} 10 20 0 0 {name=l1\nlab=0}\n"
                                    "C {devices/gnd} 30 20 0 0 {name=l2\nlab=GND}\n")
