"""Unit tests for xsch that need no xschem binary:  python3 -m unittest discover -s tests"""
import contextlib
import io
import os
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from xsch import bench, bus, check, config, connect, erc, geom, groups, netlist, place, schfile  # noqa: E402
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
        self.assertAlmostEqual(b[2] - b[0], geom.text_width("abcd"))
        f = geom.text_bbox("abcd", 100, 50, 0, 1, 0.25)
        self.assertEqual(f[2], 100)                                 # flip 1: text ends at the anchor
        v = geom.text_bbox("abcd", 100, 50, 1, 0, 0.25)
        self.assertEqual(v[0], 100 - geom.LINE_HEIGHT * 0.25)       # rot 1: vertical, rising from the anchor
        self.assertEqual(v[3], 50 + geom.text_width("abcd"))
        c = geom.text_bbox("abcd", 100, 50, 0, 0, 0.25, hcenter=True, vcenter=True)
        self.assertAlmostEqual((c[0] + c[2]) / 2, 100)              # centred on the anchor, both ways
        self.assertAlmostEqual((c[1] + c[3]) / 2, 50)

    def test_text_width_is_what_xschem_draws(self):
        # measured on xschem-claude (xschem get bbox_selected, zoomed in), DejaVu Sans
        for text, size, drawn in (("10 uA while Q is high", 0.25, 137.3), ("2 uA", 0.25, 29.5),
                                  ("iiiiiiiiiillllllllll", 0.25, 72.1), ("MMMMMMMMMMWWWWWWWWWW", 0.25, 241.0),
                                  ("title: a level shifter (draft 3)", 0.4, 288.9), ("nfet_g5v0d10v5", 0.2, 84.9)):
            self.assertAlmostEqual(geom.text_width(text, size), drawn, delta=0.006 * drawn)
        self.assertEqual(geom.text_width("short\nthe longer line"), geom.text_width("the longer line"))
        two = geom.text_bbox("a\nb", 0, 0, 0, 0, 0.25)
        self.assertAlmostEqual(two[3], 30.25)                       # 15.1 a line at size 0.25, as measured

    def test_wrap_fills_lines_up_to_the_limit(self):
        note = "one two three four five six seven eight nine ten"
        lines = geom.wrap(note, 80)
        self.assertEqual(" ".join(lines), note)
        self.assertTrue(all(geom.text_width(ln) <= 80 for ln in lines))
        self.assertGreater(geom.text_width(lines[0] + " " + lines[1].split()[0]), 80)     # the first line is full
        self.assertEqual(geom.wrap("kept\nas written, however long the second line is", 40),
                         ["kept", "as written, however long the second line is"])
        self.assertEqual(geom.wrap("averyveryverylongword and", 40), ["averyveryverylongword", "and"])
        self.assertEqual(geom.wrap("", 40), [""])

    def test_a_pin_lead_is_read_from_the_symbol(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "lib"))
            head = 'v {xschem version=3.4.8RC file_version=1.3}\nK {type=nmos\nformat="@name @pinlist"\ntemplate="name=M1"}\n'
            def pin(n, x, y):
                return f"B 5 {x - 2.5} {y - 2.5} {x + 2.5} {y + 2.5} {{name={n} dir=inout}}\n"
            with open(os.path.join(d, "lib", "fet.sym"), "w") as f:       # D and S with vertical leads, G horizontal, B none
                f.write(head + "L 4 20 -30 20 -17.5 {}\nL 4 20 17.5 20 30 {}\nL 4 -20 0 -5 0 {}\nL 4 5 -17.5 20 -17.5 {}\n"
                        + pin("D", 20, -30) + pin("G", -20, 0) + pin("S", 20, 30) + pin("B", 20, 0))
            with open(os.path.join(d, "lib", "blk.sym"), "w") as f:       # a block: side pins far from the middle, one on top
                f.write(head + "B 4 -80 -140 80 140 {}\nL 4 -100 -120 -80 -120 {}\nL 4 0 -160 0 -140 {}\n"
                        + pin("IN", -100, -120) + pin("VDD", 0, -160) + pin("EDGE", 80, 120) + pin("CORNER", 80, 140))
            cache = geom.SymbolCache([d])
            fet, blk = cache.get("lib/fet"), cache.get("lib/blk")
            self.assertEqual([fet.lead(p) for p in "DGSB"], ["up", "left", "down", "right"])
            # IN is further above the origin than beside it, and still a left pin: its lead says so
            self.assertEqual([blk.lead(p) for p in ("IN", "VDD", "EDGE", "CORNER")], ["left", "up", "right", "down"])
            recs = schfile.parse("C {lib/fet} 0 0 1 0 {name=M1}\nC {lib/fet} 0 0 2 1 {name=M2}\n")
            lying, turned = geom.placed_instances(recs, cache)
            self.assertEqual((lying.lead("D"), lying.lead("G")), ("right", "up"))      # rot 1 turns the leads with the device
            self.assertEqual((turned.lead("D"), turned.lead("G")), ("down", "left"))   # rot 2 and flip: upside down, gate still left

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
            self.assertAlmostEqual(box[2] - box[0], geom.text_width("{vos}", 0.2))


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


class StyleTests(unittest.TestCase):
    """How a sheet is drawn (the owner's review of 2026-12-31): a pin is left the way its lead points, on every
    side of the device; no four wires meet in one point; no text passes the drawing's right edge."""

    def _found(self, d, draw):
        s = _fets({}, {})                      # M1 at (0,0), M2 at (200,0): d on top at y = -40, s below at y = 40
        draw(s)
        return check.style(schfile.parse(s.dumps()), geom.SymbolCache([_lib_with_fet(d)]))

    def test_a_top_or_bottom_pin_is_left_along_its_lead(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self._found(d, lambda s: (s.wire(0, -40, 100, -40), s.wire(200, 40, 100, 40))), [
                "M1.d at (0,-40) is on the top of the device and its wire arrives from the right: leave the pin upwards, then turn",
                "M2.s at (200,40) is on the bottom of the device and its wire arrives from the left: leave the pin downwards, then turn"])
            # up from the pin and then across, which is what vh() draws; hv() arrives on the other pin from above
            self.assertEqual(self._found(d, lambda s: (s.vh(0, -40, 100, -80), s.hv(100, -80, 200, -40))), [])
            # a device hanging on a rail: the wire passes over the pin and makes a T with the lead
            self.assertEqual(self._found(d, lambda s: s.wire(-100, -40, 300, -40)), [])
            # a port's pin is where a name is attached, not a lead
            def port(s):
                s.inst("lib/port", "p1", 400, 0, attrs={"lab": "A"})
                s.wire(400, -40, 300, -40)
            self.assertEqual(self._found(d, port), [])
            # a device laid down (rot 1) has its leads lying: a wire along the row continues them
            def lying(s):
                s.inst("lib/nfet", "M3", 600, 0, rot=1)
                s.wire(640, 0, 700, 0)
            self.assertEqual(self._found(d, lying), [])

    def test_a_side_pin_is_left_sideways_and_a_strap_to_the_own_pin_is_fine(self):
        with tempfile.TemporaryDirectory() as d:
            schfile.write_sym(os.path.join(d, "lib", "fet4.sym"), "fet4", [], [("d", "inout", 20, -40, "t"), ("s", "inout", 20, 40, "b"),
                              ("g", "inout", -20, 0, "l"), ("b", "inout", 20, 0, "r")], 20, 40, template="name=M1", sym_type="nmos", title=False)
            cache = geom.SymbolCache([d])
            def found(draw, flip=0):
                s = schfile.Sheet()
                s.inst("lib/fet4", "M1", 0, 0, flip=flip)
                draw(s)
                return check.style(schfile.parse(s.dumps()), cache)
            # a gate is reached from its side: a vertical wire that ends on it makes a corner at the pin
            self.assertEqual(found(lambda s: s.wire(-20, 0, -20, 100)), [
                "M1.g at (-20,0) is on the left of the device and its wire arrives from below: leave the pin to the left, then turn"])
            self.assertEqual(found(lambda s: s.wire(20, 0, 20, -100), flip=1), [
                "M1.g at (20,0) is on the right of the device and its wire arrives from above: leave the pin to the right, then turn"])
            self.assertEqual(found(lambda s: s.hv(-20, 0, -60, 100)), [])               # out to the left, then down
            self.assertEqual(found(lambda s: s.wire(-20, -100, -20, 100)), [])          # a line passing the gate: a T with its lead
            self.assertEqual(found(lambda s: s.wire(20, 0, 20, 40)), [])                # the body strapped to the source, on the device's own line
            self.assertEqual(found(lambda s: s.wire(20, 0, 100, 0)), [])                # the body wired away to the right
            # a top pin reached from below would run through the device
            self.assertEqual(found(lambda s: (s.wire(20, -40, 20, -20), s.wire(20, -20, 100, -20))), [
                "M1.d at (20,-40) is on the top of the device and its wire arrives from below: leave the pin upwards, then turn"])

    def test_vh_and_hv_are_two_wires_or_one(self):
        s = schfile.Sheet()
        s.vh(0, -40, 100, -80)
        s.hv(0, 0, 100, 50)
        s.vh(0, 0, 0, 90)                      # nothing to turn: one wire
        self.assertEqual(s.lines[1:], ["N 0 -40 0 -80 {}\n", "N 0 -80 100 -80 {}\n", "N 0 0 100 0 {}\n", "N 100 0 100 50 {}\n",
                                       "N 0 0 0 90 {}\n"])

    def test_four_wires_in_one_point_read_as_a_crossing(self):
        with tempfile.TemporaryDirectory() as d:
            def cross(s):
                s.wire(100, -200, 100, -100)
                s.wire(100, -100, 100, 0)
                s.wire(0, -100, 100, -100)
                s.wire(100, -100, 200, -100)
            self.assertEqual(self._found(d, cross), ["four wires meet at (100,-100), which reads as a crossing: move one branch "
                                                     "along the trunk so that two T junctions show"])
            def crossing(s):                   # two wires that cross without an end in the point are not joined at all
                s.wire(100, -200, 100, 0)
                s.wire(0, -100, 200, -100)
            self.assertEqual(self._found(d, crossing), [])
            def staggered(s):
                s.wire(100, -200, 100, 0)
                s.wire(0, -100, 100, -100)
                s.wire(100, -120, 200, -120)
            self.assertEqual(self._found(d, staggered), [])

    def test_a_text_does_not_pass_the_drawings_right_edge(self):
        with tempfile.TemporaryDirectory() as d:
            note = "A note that is much longer than the two devices under it are wide, in one line."
            def long(s):
                s.wire(0, -40, 0, -100)        # the rightmost pin is M2's, at x = 200
                s.text(note, -100, -300)
            (found,) = self._found(d, long)
            self.assertEqual(found, 'text "A note that is much longer than ..." ends at x = 409, 209 past the drawing\'s right edge '
                                    "(200): wrap it there")
            def wrapped(s):
                s.wire(0, -40, 0, -100)
                self.assertEqual(s.notes([note, "Short."], (-100, -100, 200, 40), title="two devices"), "above")
            self.assertEqual(self._found(d, wrapped), [])
            s = schfile.Sheet()
            s.notes([note, "Short."], (-100, -100, 200, 40), title="two devices")
            title, first, last = schfile.texts(schfile.parse(s.dumps()))
            self.assertEqual((title.text, title.size, title.xy), ("two devices", 0.4, (-100, -306)))
            self.assertEqual(first.text, "A note that is much longer than the two\ndevices under it are wide, in one line.")
            self.assertEqual((first.xy, last.xy), ((-100, -241), (-100, -200)))       # the last line 100 above the drawing's top
            one = schfile.Sheet()                                                      # one-line notes keep a pitch of 25
            one.notes(["a", "b", "c"], (0, 100, 2000, 900))
            self.assertEqual([r.xy[1] for r in schfile.texts(schfile.parse(one.dumps()))], [-50, -25, 0])
            # a text that passes the edge by less than the estimate is good for is left alone
            def close(s):
                s.wire(0, -40, 0, -100)
                s.text("x" * 38, -100, -300)
            self.assertEqual(self._found(d, close), [])

    def test_the_notes_of_a_narrow_sheet_stand_beside_the_drawing(self):
        long = ("word " * 50).strip()
        narrow = schfile.Sheet()              # 600 x 500 with three long notes: above it they would make a tall page
        self.assertEqual(narrow.notes([long] * 3, (0, 0, 600, 500), title="a narrow cell and what it is for, said at some length"), "beside")
        texts = list(schfile.texts(schfile.parse(narrow.dumps())))
        self.assertEqual({r.xy[0] for r in texts}, {760})                    # 160 right of the rightmost pin
        self.assertEqual(texts[0].xy[1], 0)                                   # its top at the drawing's top
        self.assertTrue(all(geom.text_width(r.text, r.size) <= 300 for r in texts))       # wrapped to a column
        self.assertLess(texts[-1].xy[1] + (texts[-1].text.count("\n") + 1) * 15.125, 500)   # and no taller than the drawing
        with tempfile.TemporaryDirectory() as d:                              # a text beside the drawing is not past its edge
            s = _fets({}, {})
            s.wire(0, -40, 0, -100)
            s.notes([long], (0, -100, 200, 40), where="beside")
            self.assertEqual(check.style(schfile.parse(s.dumps()), geom.SymbolCache([_lib_with_fet(d)])), [])
        wide = schfile.Sheet()                # 1840 x 900 with eleven such notes: above, wrapped at the right edge
        self.assertEqual(wide.notes([long] * 11, (-400, -400, 1440, 500), title="a level shifter"), "above")
        self.assertTrue(all(r.xy[0] == -400 and geom.text_width(r.text, r.size) <= 1840 for r in schfile.texts(schfile.parse(wide.dumps()))))
        medium = schfile.Sheet()              # beside would show it a fifth larger: not enough to leave the usual place
        self.assertEqual(medium.notes([("word " * 30).strip()] * 2, (0, 0, 900, 700), title="a medium cell"), "above")
        self.assertEqual(medium.notes([long], (0, 0, 900, 700), where="beside"), "beside")       # either can be forced

    def test_a_leg_current_is_centred_and_never_a_zero(self):
        s = schfile.Sheet()
        s.leg(120, -400, "10 uA while Q is high")
        s.leg(120, 400, "2 uA", below=True)
        self.assertEqual(s.lines[1:], ["T {10 uA while Q is high} 120 -440 0 0 0.25 0.25 {hcenter=true}\n",
                                       "T {2 uA} 120 415 0 0 0.25 0.25 {hcenter=true}\n"])
        first = next(schfile.texts(schfile.parse(s.dumps())))
        box = geom.text_bbox(first.text, *first.xy, 0, 0, 0.25, *geom.centred(first.attrs))
        self.assertAlmostEqual((box[0] + box[2]) / 2, 120)
        for zero in ("0", " 0 ", "0 uA", "0.0 A", "0 (start-up)", ".0 uA"):
            with self.assertRaisesRegex(ValueError, "gets no text, not a zero"):
                s.leg(0, 0, zero)
        for fine in ("0.5 uA", "10 uA", "20 nA (tail)", "0.25 uA"):
            self.assertFalse(schfile.is_zero(fine))

    def test_the_style_command(self):
        with tempfile.TemporaryDirectory() as d:
            lib = _lib_with_fet(d)
            sch = os.path.join(d, "t.sch")
            s = _fets({}, {})
            s.wire(0, -40, 100, -40)
            with open(sch, "w") as f:
                f.write(s.dumps())
            rc, out = _run("style", sch, "--lib", lib)
            self.assertEqual(rc, 1)
            self.assertEqual(out.splitlines()[0], "1 style finding(s):")
            self.assertIn("  M1.d at (0,-40) is on the top of the device", out)
            with open(sch, "w") as f:
                f.write(_fets({}, {}).dumps())
            rc, out = _run("style", sch, "--lib", lib)
            self.assertEqual((rc, out), (0, "no style findings (text widths are estimates; confirm with a render)\n"))
            with open(sch, "a") as f:
                f.write("C {lib/absent} 400 0 0 0 {name=X9}\n")
            rc, out = _run("style", sch, "--lib", lib)
            self.assertEqual(rc, 2)
            self.assertIn("INCOMPLETE", out)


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
            f.write("** sch_path: t.sch\nM1 d g s b nfet W=2\nM2 d g s b nfet W=2\n.end\n")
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
            good.path((0, -40), (0, -60), (200, -60), (200, -40))      # drain to drain, source to source: no pin is
            good.path((0, 40), (0, 60), (200, 60), (200, 40))          # left open, and each is left along its lead
            with open(os.path.join(d, "t.sch"), "w") as f:
                f.write(good.dumps())
            with _cwd(d), _env(XSCH_CONFIG=None, XSCHEM=None, FAKE_DECK=deck, FAKE_SAYS=None):
                rc, out = _run("verify", "t.sch", "--no-render")
                self.assertEqual(out, "netlist   ok    out/t.spice, 2 device lines\nautonets  ok\nerc       ok\n"
                                      "overlaps  none\nstyle     ok\ngroups    ok    1 group(s)\nPASS\n")
                self.assertEqual(rc, 0)
                rc, out = _run("verify", "t.sch", "--no-render", "--against", deck)
                self.assertIn("guard     ok    EQUIVALENT: 2 element lines compared", out)
                # pins left open are warnings: shown under the erc step, counted on the last line, and the sheet passes
                loose = _fets({"W": "2"}, {"W": "2"})
                with open(os.path.join(d, "t.sch"), "w") as f:
                    f.write(loose.dumps())
                rc, out = _run("verify", "t.sch", "--no-render")
                self.assertEqual(rc, 0)
                self.assertIn("erc       ok    4 warning(s)\n            warning: M1 d: the only connection of an unnamed net\n", out)
                self.assertEqual(out.splitlines()[-1], "PASS with 4 warning(s)")
                # a drawing fault is a warning too: shown under the style step, counted, and the sheet passes
                sideways = _fets({"W": "2"}, {"W": "2"})
                sideways.wire(0, -40, 200, -40)
                sideways.path((0, 40), (0, 60), (200, 60), (200, 40))
                with open(os.path.join(d, "t.sch"), "w") as f:
                    f.write(sideways.dumps())
                rc, out = _run("verify", "t.sch", "--no-render")
                self.assertEqual(rc, 0)
                self.assertIn("style     ok    2 warning(s)\n            M1.d at (0,-40) is on the top of the device and its wire "
                              "arrives from the right: leave the pin upwards, then turn\n", out)
                self.assertEqual(out.splitlines()[-1], "PASS with 2 warning(s)")
                with open(os.path.join(d, "t.sch"), "w") as f:
                    f.write(good.dumps())
                # an auto-named net, a symbol xschem did not find, a group edited apart: three failures, all named
                with open(deck, "w") as f:
                    f.write("M1 d net3 s b nfet W=2\nM2 d net3 s b nfet W=3\n.end\n")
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

    def test_render_annotate_needs_a_raw_file(self):
        with tempfile.TemporaryDirectory() as d:
            d = os.path.realpath(d)
            with _cwd(d), _env(XSCH_CONFIG=None, XSCHEM=None):
                with self.assertRaisesRegex(FileNotFoundError, r"no raw file .*xsch_out/t\.raw: a bench writes one"):
                    _run("render", "t.sch", "--annotate")              # the default: beside the deck
                with self.assertRaisesRegex(FileNotFoundError, r"no raw file .*/else\.raw"):
                    _run("render", "t.sch", "--annotate", "else.raw")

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
            self.assertIn("legs without a current: MP2 MN1 MN0  (where a leg carries a static current", rep)
            self.assertIn("on no rail: MN9", rep)
            self.assertEqual(sum(r.text == "5 uA" for r in schfile.texts(recs)), 1)

    def test_a_leg_shows_a_current_only_when_it_carries_a_static_one(self):
        with tempfile.TemporaryDirectory() as d:
            cache = _place_lib(d)
            c = _ota(cache)
            c.currents(MP1="5 uA", MP2=None, MN1="10 uA (tail)", MN0=None)      # None: this leg carries none
            sheet = c.build()
            legs = [r for r in schfile.texts(schfile.parse(sheet.dumps())) if r.attrs.get("hcenter") == "true"]
            self.assertEqual(sorted(r.text for r in legs), ["10 uA (tail)", "5 uA"])
            self.assertEqual(next(r for r in legs if r.text == "5 uA").xy[0], c.xy("MP1", "S")[0])   # centred on the leg
            self.assertNotIn("legs without a current", "\n".join(c.report()))
            for zero in ("0", "0 uA", "0.0 A", "0 (start-up)"):
                with self.assertRaisesRegex(place.PlaceError, "not a zero: currents\\(MP2=None\\)"):
                    c.currents(MP2=zero)
            c.currents(MP2="0.5 uA")                                            # a small current is a current
            logic = place.Cell("inv", FakePdk, cache=cache, static=False)       # a cell without static current
            logic.ports(inp="A", out="Y")
            logic.devices("MP1 p Y A VDD W=2 L=1\nMN1 n Y A VSS W=1 L=1")
            logic.columns("MP1 MN1")
            logic.build()
            self.assertNotIn("current", "\n".join(logic.report()))

    def test_a_note_is_wrapped_at_the_drawings_right_edge(self):
        with tempfile.TemporaryDirectory() as d:
            c = _ota(_place_lib(d))
            c.title("ota: a five-transistor amplifier")
            long_note = "This note is far longer than the drawing under it is wide. " * 6
            c.note(long_note.strip())
            c.note("A short one.")
            recs = schfile.parse(c.build().dumps())
            self.assertEqual(check.style(recs, c.cache), [])                    # nothing past the edge, no pin reached sideways
            edge = check.right_edge(recs, c.cache)
            texts = {r.text.split(" ")[0]: r for r in schfile.texts(recs)}
            wrapped, short, title = texts["This"], texts["A"], texts["ota:"]
            self.assertGreater(wrapped.text.count("\n"), 1)
            self.assertEqual(wrapped.text.replace("\n", " "), long_note.strip())
            self.assertLessEqual(geom.text_width(wrapped.text) + wrapped.xy[0], edge)
            lines = wrapped.text.count("\n") + 1                                # the block grows upwards
            self.assertAlmostEqual(short.xy[1] - wrapped.xy[1], 25 + (lines - 1) * 15.125, delta=1)
            self.assertEqual(wrapped.xy[1] - title.xy[1], 65)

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

    def test_a_label_stub_leaves_a_blocks_top_pin_along_its_lead(self):
        with tempfile.TemporaryDirectory() as d:
            cache = _place_lib(d)
            _sym(os.path.join(d, "pdk", "sw3.sym"), "subcircuit", [("A", -40, 0), ("B", 40, 0), ("T", 0, -50), ("U", 0, 50)])
            c = place.Cell("far", FakePdk, cache=cache)
            c.devices("MP1 p x en VDD W=1 L=1\nMN1 n x en VSS W=1 L=1\nMN3 n VDD x z W=1 L=1\nMN4 n z x VSS W=1 L=1")
            c.block("x1", "pdk/sw3", {"A": "x", "B": "z", "T": "en", "U": "z"})
            c.ports(inp="en", out="z")
            c.columns("MP1 MN1 | x1 | MN3 MN4")
            recs = schfile.parse(c.build().dumps())
            self.assertEqual([f for f in check.style(recs, cache) if "x1." in f], [])     # no block pin is reached sideways
            tx, ty = c.xy("x1", "T")
            ux, uy = c.xy("x1", "U")
            ax, ay = c.xy("x1", "A")
            wires = {tuple(w.coords) for w in schfile.wires(recs)}
            self.assertIn((tx, ty, tx, ty - 40), wires)               # up from the top pin, down from the bottom one
            self.assertIn((ux, uy, ux, uy + 40), wires)
            self.assertIn((ax, ay, ax - 40, ay), wires)               # a side pin's stub still runs sideways

    def test_a_port_on_a_leg_joins_beside_the_trunk_so_that_no_four_wires_meet(self):
        with tempfile.TemporaryDirectory() as d:
            cache = _place_lib(d)
            c = place.Cell("stage", FakePdk, cache=cache, static=False)
            c.ports(inp="g", out="out")
            c.devices("MP1 p out g VDD W=1 L=1\nMN1 n out g VSS W=1 L=1\nMN3 n VDD out VSS W=1 L=1")
            c.columns("~ MP1 MN1 | ~ MN3")          # out: both drains of the leg, the port to the left, MN3's gate to the right
            recs = schfile.parse(c.build().dumps())
            self.assertEqual(c.by_label, {})
            self.assertEqual(check.style(recs, cache), [])
            x, top = c.xy("MP1", "D")
            bottom = c.xy("MN1", "D")[1]
            wires = [w.coords for w in schfile.wires(recs)]
            port = next(r for r in schfile.instances(recs) if r.attrs.get("lab") == "out")
            trunk = next(w for w in wires if w[1] == w[3] and min(w[0], w[2]) == x and max(w[0], w[2]) > x)
            self.assertEqual(abs(port.xy[1] - trunk[1]), 20)          # the port's branch runs 20 units beside the trunk
            self.assertIn((port.xy[0], port.xy[1], x, port.xy[1]), wires)
            self.assertTrue(top < port.xy[1] < bottom and top < trunk[1] < bottom)    # and both join the leg's own line
            self.assertEqual(check._ways(wires, x, trunk[1]), {"up", "down", "right"})
            self.assertEqual(check._ways(wires, x, port.xy[1]), {"up", "down", "left"})

    def test_the_npn_helper_labels_its_substrate_and_returns_the_pins(self):
        from xsch.pdk import sky130
        s = schfile.Sheet(cache=geom.SymbolCache([]))
        pins = sky130.npn(s, "Q1", 300, 0)
        self.assertEqual(pins, {})                                   # no symbol library here: no pins, no error
        self.assertIn("C {sky130_fd_pr/npn_05v5} 300 0 0 0 {name=Q1", s.dumps())
        self.assertIn("C {devices/lab_pin} 320 0 0 1 {name=l1\nsig_type=std_logic\nlab=VSS}", s.dumps())
        s = schfile.Sheet(cache=geom.SymbolCache([]))
        sky130.npn(s, "Q1", 300, 0, substrate=None)
        self.assertNotIn("lab_pin", s.dumps())

    def test_the_coordinate_example_regenerates_byte_for_byte(self):
        # the one example whose generator needs neither xschem nor symbol files
        import importlib.util
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples")
        spec = importlib.util.spec_from_file_location("gen_dabg_gm1", os.path.join(root, "dabg_gm1", "gen_dabg_gm1.py"))
        gen = importlib.util.module_from_spec(spec)
        with tempfile.TemporaryDirectory() as d, _cwd(d), _env(XSCH_CONFIG=None):
            spec.loader.exec_module(gen)
            got = gen.build().dumps()
        with open(os.path.join(root, "lib", "xk", "dabg_gm1.sch"), encoding="utf-8") as f:
            self.assertEqual(got, f.read())

    def test_a_metal_resistor_is_a_two_lead_res(self):
        from xsch.pdk import sky130
        d = sky130.device("res", ["fb", "INN"], {"model": "res_generic_m1", "W": "1", "L": "2"}, "VDD", "VSS")
        self.assertEqual((d["symref"], d["nets"], d["leads"]), ("sky130_fd_pr/res_generic_m1", {"P": "fb", "M": "INN"}, ("P", "M")))
        self.assertEqual(d["attrs"], {"W": "1", "L": "2", "model": "res_generic_m1", "mult": "1"})
        for nets, par in ((["a", "b", "VSS"], {"model": "res_generic_m3", "W": "1", "L": "1"}), (["a", "b"], {"model": "res_generic_m3", "L": "1"})):
            with self.assertRaisesRegex(ValueError, "takes the nets p m and needs W= and L="):
                sky130.device("res", nets, par, "VDD", "VSS")
        poly = sky130.device("res", ["a", "b"], {"L": "4"}, "VDD", "VSS")       # the poly resistor keeps its body pin
        self.assertEqual(poly["nets"], {"P": "a", "M": "b", "B": "VSS"})
        s = schfile.Sheet(cache=geom.SymbolCache([]))
        sky130.res_metal(s, "RBRK", 0, 0, 1, 2, layer="m2")
        self.assertIn("C {sky130_fd_pr/res_generic_m2} 0 0 0 0 {name=RBRK", s.dumps())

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


# ------------------------------------------------------------------------- buses and connectivity
def _dsym(path, sym_type, pins, template="name=X1", more="", fmt="@name @pinlist"):
    """A symbol file with directed pins [(name, dir, x, y)]; `more` is extra lines of its K block."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    body = "".join(f"B 5 {x - 2.5} {y - 2.5} {x + 2.5} {y + 2.5} {{name={n} dir={way}}}\n" for n, way, x, y in pins)
    with open(path, "w") as f:
        f.write("v {xschem version=3.4.8RC file_version=1.3}\nG {}\n"
                f'K {{type={sym_type}\n{more}format="{fmt}"\ntemplate="{template}"}}\n'
                "V {}\nS {}\nF {}\nE {}\nL 4 -20 -30 20 30 {}\n" + body)


def _erc_lib(d):
    """Labels, pins, a global ground, a no-connect, a bus tap, two-lead devices, and two cells:
    lib/conv (VIN in, D[7:0] out) and lib/load5 (T[4:0] in)."""
    dev = os.path.join(d, "devices")
    for name, t in (("lab_pin", "label"), ("lab_wire", "label"), ("ipin", "ipin"), ("opin", "opin"), ("iopin", "iopin")):
        _dsym(os.path.join(dev, name + ".sym"), t, [("p", "inout", 0, 0)], "name=p1 lab=x")
    _dsym(os.path.join(dev, "gnd.sym"), "label", [("p", "inout", 0, 0)], "name=l1 lab=0", "global=ground\n")
    _dsym(os.path.join(dev, "noconn.sym"), "noconn", [("p", "inout", 0, 0)], "name=l1")
    _dsym(os.path.join(dev, "bus_tap.sym"), "bus_tap", [("tap", "inout", 10, -10), ("bus", "inout", 0, 0)], "name=l1 lab=[0]")
    _dsym(os.path.join(dev, "res.sym"), "resistor", [("P", "inout", 0, -30), ("M", "inout", 0, 30)], "name=R1 value=1")
    _dsym(os.path.join(dev, "vsource.sym"), "vsource", [("p", "inout", 0, -30), ("m", "inout", 0, 30)], "name=V1 value=1")
    _dsym(os.path.join(d, "pdk", "nfet.sym"), "nmos", [("D", "inout", 20, -30), ("G", "in", -20, 0), ("S", "inout", 20, 30)])
    _dsym(os.path.join(d, "lib", "conv.sym"), "subcircuit", [("VIN", "in", -100, 0), ("D[7:0]", "out", 100, 0)])
    _dsym(os.path.join(d, "lib", "load5.sym"), "subcircuit", [("T[4:0]", "in", -60, 0)])
    return geom.SymbolCache([d])


def _front(s):
    """A source into the converter; the converter's output pin D[7:0] lands at (0, 0)."""
    v = s.inst("devices/vsource", "VCODE", -300, 60)
    s.gnd(*v["m"])
    s.path(v["p"], (-300, 0), (-200, 0))
    s.lab(-260, 0, "CODE", wire=True)
    return s.inst("lib/conv", "xadc", -100, 0)


def _found(s, cache):
    return erc.read(schfile.parse(s.dumps()), cache).findings


def _classes(found):
    """E for each error and w for each warning, in the order reported."""
    return "".join("w" if f.warning else "E" for f in found)


class BusTests(unittest.TestCase):
    def test_expand_as_xschem_does(self):
        # each line is what `xschem expandlabel` of xschem-claude answers
        for label, want in {"T[7:0]": "T[7] T[6] T[5] T[4] T[3] T[2] T[1] T[0]", "5*LO": "LO LO LO LO LO",
                            "nb[57..55]": "nb57 nb56 nb55", "2*(A,B)": "A B A B", "A[3:0],B": "A[3] A[2] A[1] A[0] B",
                            "D[0:3]": "D[0] D[1] D[2] D[3]", "A[6:0:2]": "A[6] A[4] A[2] A[0]", "T[7]": "T[7]",
                            "A[1:0]B": "A[1]B A[0]B", "x,2*y,z[1:0]": "x y y z[1] z[0]", "T[3:3]": "T[3]",
                            "2*A[1:0]": "A[1] A[0] A[1] A[0]"}.items():
            self.assertEqual(bus.expand(label), want.split(), label)
        self.assertEqual(bus.expand("A B"), ["A B"])              # not bus notation: one bit of that name
        self.assertEqual(bus.expand("2*(A"), ["2*(A"])
        self.assertEqual(bus.width("R[3:0]"), 4)
        self.assertEqual(bus.base("T[7:0]"), "T")

    def test_compress_for_reports(self):
        self.assertEqual(bus.compress(["T[7]", "T[6]", "T[5]"]), "T[7:5]")
        self.assertEqual(bus.compress(["D[0]", "D[1]", "D[3]"]), "D[0:1],D[3]")
        self.assertEqual(bus.compress(["LO"] * 5), "5*LO")
        self.assertEqual(bus.compress(["A", "B[1]", "B[0]", "nb5"]), "A,B[1:0],nb5")

    def test_writer_buses_taps_and_placed_pins(self):
        with tempfile.TemporaryDirectory() as d:
            cache = _erc_lib(d)
            s = schfile.Sheet(header="", cache=cache)
            self.assertEqual(s.inst("pdk/nfet", "M1", 100, 200), {"D": (120, 170), "G": (80, 200), "S": (120, 230)})
            self.assertEqual(s.inst("pdk/nfet", "M2", 100, 200, flip=1)["G"], (120, 200))      # mirrored: gate at the right
            self.assertEqual(s.inst("pdk/nfet", "M3", 100, 200, rot=1)["D"], (130, 220))
            with self.assertRaisesRegex(KeyError, "pdk/nfet has no pin 'B'; pins: D G S"):
                s.inst("pdk/nfet", "M4", 0, 0)["B"]
            with self.assertRaisesRegex(KeyError, "lib/none was not found"):
                s.inst("lib/none", "X1", 0, 0)["A"]
            s = schfile.Sheet(header="", cache=cache)
            s.bus((0, 0), (0, 0), (190, 0), lab="T[7:0]")
            self.assertEqual(s.tap(190, 0, "[4:0]"), {"tap": (200, -10), "bus": (190, 0)})
            self.assertEqual(s.tap(190, 0, "[4:0]", flip=1)["tap"], (180, -10))
            s.noconn(130, -50, 3)
            s.noconn(130, -50)
            self.assertEqual(s.dumps(), "N 0 0 190 0 {bus=true}\n"
                                        "C {devices/lab_wire} 100 0 0 0 {name=l1\nsig_type=std_logic\nlab=T[7:0]}\n"
                                        "C {devices/bus_tap} 190 0 0 0 {name=l2\nlab=[4:0]}\n"
                                        "C {devices/bus_tap} 190 0 0 1 {name=l3\nlab=[4:0]}\n"
                                        "C {devices/noconn} 130 -50 0 0 {name=l4[2:0]}\n"
                                        "C {devices/noconn} 130 -50 0 0 {name=l5}\n")
        with self.assertRaisesRegex(FileNotFoundError, "devices/bus_tap was not found"):
            schfile.Sheet(cache=geom.SymbolCache([])).tap(0, 0, "[0]")


class ErcTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.cache = _erc_lib(self.d)

    def tearDown(self):
        self.tmp.cleanup()

    def sheet(self):
        return schfile.Sheet(cache=self.cache)

    def tapped(self, s):
        """The converter's bus T[7:0], bits [4:0] tapped off to the load: T[7:5] drive nothing."""
        _front(s)
        s.bus((0, 0), (190, 0), lab="T[7:0]")
        s.bus(s.tap(190, 0, "[4:0]")["tap"], (200, -100), s.inst("lib/load5", "xload", 300, -100)["T[4:0]"])

    def test_open_output_bits(self):
        s = self.sheet()
        self.tapped(s)
        self.assertEqual(_found(s, self.cache), ["xadc D[7:5]: outputs that drive nothing (net T[7:5])"])
        s = self.sheet()                    # the same connection made by name, no tap
        _front(s)
        s.bus((0, 0), (100, 0), lab="T[7:0]")
        s.bus((160, -100), s.inst("lib/load5", "xload", 300, -100)["T[4:0]"], lab="T[4:0]")
        self.assertEqual(_found(s, self.cache), ["xadc D[7:5]: outputs that drive nothing (net T[7:5])"])
        s = self.sheet()                    # nothing drawn on the pin at all
        _front(s)
        self.assertEqual(_found(s, self.cache), ["xadc D[7:0]: outputs that drive nothing (an unnamed net)"])

    def test_what_floats_is_a_warning_and_does_not_fail(self):
        s = self.sheet()
        self.tapped(s)
        path = s.write(os.path.join(self.d, "top.sch"))
        found = erc.check(path, self.cache)
        self.assertEqual((_classes(found), erc.errors(found), erc.count(found)), ("w", [], "1 warning(s)"))
        self.assertEqual(erc.lines(found), ["warning: xadc D[7:5]: outputs that drive nothing (net T[7:5])"])
        self.assertEqual(_run("erc", path, "--lib", self.d),
                         (0, "warning: xadc D[7:5]: outputs that drive nothing (net T[7:5])\n"))
        s = self.sheet()                    # a width that does not fit comes first, and fails
        self.tapped(s)
        s.lab(*s.inst("lib/load5", "xmore", 300, 200)["T[4:0]"], "U[7:0]")
        path = s.write(os.path.join(self.d, "top.sch"))
        found = erc.check(path, self.cache)
        self.assertEqual((_classes(found), erc.count(found)), ("Eww", "1 error(s), 2 warning(s)"))
        rc, out = _run("erc", path, "--lib", self.d)
        self.assertEqual((rc, out.splitlines()[0]), (1, "error: xmore T[4:0]: 5 bits on the 8-bit net U[7:0]"))
        self.assertEqual([ln.split(":")[0] for ln in out.splitlines()], ["error", "warning", "warning"])
        self.assertEqual(erc.count([]), "")

    def test_a_no_connect_of_the_net_width_waives(self):
        for width, want in ((3, []), (1, ["l6: a 1-bit no-connect on the 3-bit net T[7:5]; name it l6[2:0]"])):
            s = self.sheet()
            self.tapped(s)
            s.bus(s.tap(120, 0, "[7:5]")["tap"], (130, -50))
            s.noconn(130, -50, width)
            self.assertEqual(_found(s, self.cache), want)
            self.assertEqual(_classes(_found(s, self.cache)), "E" * len(want))
        for width, want in ((8, []), (1, ["l3: a 1-bit no-connect on an unnamed net 8 bits wide; name it l3[7:0]"])):
            s = self.sheet()                # straight on the pin, no name
            _front(s)
            s.noconn(0, 0, width)
            self.assertEqual(_found(s, self.cache), want)

    def test_pin_and_net_widths(self):
        for wide, want in ((False, ["xload T[4:0]: 5 bits on the 1-bit net LO; for one net on every bit write 5*LO"]), (True, [])):
            s = self.sheet()
            pin = s.inst("lib/load5", "xload", 300, -100)["T[4:0]"]
            v = s.inst("devices/vsource", "VLO", 0, 60)
            s.gnd(*v["m"])
            if wide:
                s.path(v["p"], (0, 0), (60, 0))
                s.lab(30, 0, "LO", wire=True)
                s.bus((140, -100), pin, lab="5*LO")
            else:
                s.path(v["p"], (0, -100), pin)
                s.lab(100, -100, "LO", wire=True)
            self.assertEqual(_found(s, self.cache), want)
            self.assertEqual(_classes(_found(s, self.cache)), "E" * len(want))

    def test_bussed_instances(self):
        s = self.sheet()
        for x, name, lab in ((0, "RA[3:0]", "A[3:0]"), (100, "RB[1:0]", "A[3:0]"), (200, "RC[3:0]", "S"), (300, "RD", "S"),
                             (400, "RE[9:0]", "A[3:0],B[5:0]"), (500, "RF[5:0]", "B[5:0]")):
            r = s.inst("devices/res", name, x, 0)
            s.gnd(*r["M"])
            s.lab(*r["P"], lab)
        # RB takes A[3] and A[2] only, as xschem netlists it; a shared scalar net and W x N are right
        self.assertEqual(_found(s, self.cache), ["RB[1:0] P: 1 bit x 2 instances on the 4-bit net A[3:0]"])
        s = self.sheet()
        for x, name, lab in ((0, "xa[1:0]", "B[9:0]"), (300, "xb[1:0]", "C[4:0]"), (600, "xc", "H[6:0]")):
            s.lab(*s.inst("lib/load5", name, x, 0)["T[4:0]"], lab)
        self.assertEqual(_found(s, self.cache), ["xc T[4:0]: 5 bits on the 7-bit net H[6:0]",
                                                 "xa[1:0] T[4:0]: inputs that are not driven (net B[9:0])",
                                                 "xc T[4:0]: inputs that are not driven (net H[6:2])"])
        self.assertEqual(_classes(_found(s, self.cache)), "Eww")

    def test_taps_are_connectors(self):
        s = self.sheet()                    # the bus stops short; the load is wired to the tap's bus end
        _front(s)
        s.bus((0, 0), (100, 0), lab="T[7:0]")
        s.tap(190, 0, "[4:0]")
        s.bus((190, 0), (190, -100), s.inst("lib/load5", "xload", 300, -100)["T[4:0]"])
        self.assertEqual(_found(s, self.cache), ["xadc D[7:0]: outputs that drive nothing (net T[7:0])",
                                                 "xload T[4:0]: inputs that are not driven (an unnamed net)",
                                                 "l4: its bus end is on an unnamed net", "l4: its tapped end is on nothing"])
        self.assertEqual(_classes(_found(s, self.cache)), "wwww")
        s = self.sheet()
        s.bus((0, 0), (300, 0), lab="A[7:0]")
        s.lab(*s.inst("devices/res", "R1", 0, 30)["M"], "X")      # A[7:0] and X are in use elsewhere on the sheet
        for x, lab in ((40, "[9:8]"), (140, "[2:1]"), (240, "[0]")):
            t = s.tap(x, 0, lab)
            if lab != "[0]":
                s.bus(t["tap"], (x + 10, -60))
        got = _found(s, self.cache)
        for want, warning in (("l3: selects A[9:8], which the bus A[7:0] does not have", False),
                              ("l4: its tapped net A[2:1] connects nothing", True), ("l5: its tapped end is on nothing", True)):
            self.assertIn(want, got)
            self.assertEqual(got[got.index(want)].warning, warning, want)
        # the forms of a tap's label: a slice and digits append to the bus's base name, anything else is a name
        s = self.sheet()
        s.bus((0, 0), (300, 0), lab="A[7:0]")
        for x, lab in ((40, "[3]"), (140, "12"), (240, "X")):
            s.lab(*s.inst("devices/res", f"R{x}", x + 10, -90)["P"], "TOP")
            s.bus(s.tap(x, 0, lab)["tap"], (x + 10, -60))
        self.assertEqual([f.split(" of ")[1] for f in _found(s, self.cache) if " M: " in f], ["net A[3]", "net A12", "net X"])

    def test_floating_gate_cell_pin_and_names(self):
        s = self.sheet()
        m = s.inst("pdk/nfet", "M1", 0, 0)
        s.lab(*m["D"], "OUT")
        s.gnd(*m["S"])
        r = s.inst("devices/res", "R1", 20, -60)
        s.lab(*r["P"], "VDD")
        s.pin("ipin", -200, 100, "EN")
        s.pin("opin", 200, 100, "OUT")
        s.pin("ipin", -200, 200, "VDD")
        self.assertEqual(_found(s, self.cache), ["M1 G: an input that is not driven (an unnamed net)",
                                                 "EN: a pin of the cell that nothing in it is connected to"])
        self.assertEqual(_classes(_found(s, self.cache)), "ww")
        s = self.sheet()
        for x, name in ((0, "RB[3:0]"), (100, "RB2"), (200, "RT[3..2]"), (300, "RT3")):
            r = s.inst("devices/res", name, x, 0)
            s.gnd(*r["M"])
            s.lab(*r["P"], "S")
        self.assertEqual(_found(s, self.cache), ["RB[2] and RB2 are one name once the brackets are dropped",
                                                 "two elements are named RT3"])
        self.assertEqual(_classes(_found(s, self.cache)), "EE")

    def test_sub_cells_the_deck_and_the_command(self):
        s = self.sheet()                    # load5 itself: four resistors on a five-bit pin
        s.pin("ipin", -100, 0, "T[4:0]")
        r = s.inst("devices/res", "R[3:0]", 0, 60)
        s.bus((-100, 0), (0, 0), r["P"])
        s.gnd(*r["M"])
        s.write(os.path.join(self.d, "lib", "load5.sch"))
        top = self.sheet()
        self.tapped(top)
        s = top
        s.bus(s.tap(120, 0, "[7:5]")["tap"], (130, -50))
        s.noconn(130, -50, 3)
        path = s.write(os.path.join(self.d, "top.sch"))
        sub = ["load5: R[3:0] P: 1 bit x 4 instances on the 5-bit net T[4:0]",
               "load5: T[0]: a pin of the cell that nothing in it is connected to"]
        self.assertEqual(erc.check(path, self.cache), sub)
        self.assertEqual(_classes(erc.check(path, self.cache)), "Ew")
        # the deck adds the sub-cell with an empty body (an error), and a one-connection net the sheet does not show
        deck = _deck("xadc CODE T[7] T[6] T[5] T[4] T[3] T[2] T[1] T[0] conv\nxload T[4] T[3] T[2] T[1] T[0] load5\n"
                     "VCODE CODE 0 13\nR9 STRAY 0 1k\n* noconn T[7:5]\n.subckt conv VIN D[7] D[6]\n.ends\n"
                     ".subckt load5 T[4] T[3] T[2] T[1] T[0]\nR[3] T[4] 0 1\nR[2] T[3] 0 1\nR[1] T[2] 0 1\nR[0] T[1] 0 1\n.ends\n")
        found = erc.check(path, self.cache, deck)
        self.assertEqual(found, [sub[0], "conv: an empty body in the netlist (a symbol with no schematic behind it)",
                                 sub[1], "R9: the only connection of net STRAY in the netlist (not seen on the sheet)"])
        self.assertEqual(_classes(found), "EEww")
        rc, out = _run("erc", path, "--lib", self.d)
        self.assertEqual((rc, out), (1, f"error: {sub[0]}\nwarning: {sub[1]}\n"))
        os.remove(os.path.join(self.d, "lib", "load5.sch"))
        self.assertEqual(_run("erc", path, "--lib", self.d), (0, "no findings\n"))
        os.remove(os.path.join(self.d, "lib", "conv.sym"))                 # a symbol that is not found: no verdict
        rc, out = _run("erc", path, "--lib", self.d)
        self.assertEqual(rc, 2)
        self.assertTrue(out.startswith("no findings\nINCOMPLETE"))

    def test_a_net_taken_from_an_attribute_and_the_deck_count(self):
        self.assertEqual(erc.attr_nets("@spiceprefix@name @pinlist @body sky130_fd_pr__@model L=@L W=@W"), ["body"])
        self.assertEqual(erc.attr_nets("@name @@A @VGND @VNB @VPB @VPWR @@Y @prefix\\\\inv_1"), ["VGND", "VNB", "VPB", "VPWR"])
        self.assertEqual(erc.attr_nets("@name @pinlist @value m=@m"), [])
        self.assertEqual(erc.attr_nets("@name @pinlist @symname"), [])
        _dsym(os.path.join(self.d, "pdk", "fet3.sym"), "nmos", [("D", "inout", 20, -30), ("G", "in", -20, 0), ("S", "inout", 20, 30)],
              "name=M1 body=VSS", fmt="@name @pinlist @body @model W=@W")
        # on the instance, or the symbol's default; a net that only an attribute names is no finding either
        for body, port in (({"body": "VDD"}, "VDD"), ({}, "VSS"), ({"body": "VBB"}, None)):
            s = self.sheet()
            m = s.inst("pdk/fet3", "M1", 0, 0, attrs=body)
            s.lab(*m["D"], "A")
            s.lab(*m["G"], "A")
            s.gnd(*m["S"])
            s.pin("iopin", -200, 0, "A")
            if port:
                s.pin("iopin", -200, 100, port)                          # the body is its only connection in the cell
            self.assertEqual(_found(s, self.cache), [])
        s = self.sheet()
        s.pin("iopin", -200, 100, "VDD")                                 # without the device, the pin is open
        self.assertEqual(_found(s, self.cache), ["VDD: a pin of the cell that nothing in it is connected to"])
        # the deck's count wins for a named net: two connections there, and the open bit is dropped
        s = self.sheet()
        r = s.inst("devices/res", "R1", 0, 0)
        s.lab(*r["P"], "X")
        path = s.write(os.path.join(self.d, "one.sch"))
        self.assertEqual(erc.check(path, self.cache), ["R1 P: the only connection of net X", "R1 M: the only connection of an unnamed net"])
        self.assertEqual(erc.check(path, self.cache, _deck("R1 X net1 1\nXM1 A B X hidden\n")),
                         ["R1 M: the only connection of an unnamed net", "XM1: the only connection of net A in the netlist (not seen on the sheet)",
                          "XM1: the only connection of net B in the netlist (not seen on the sheet)"])

    def test_a_net_an_expression_reads_is_connected(self):
        self.assertEqual(erc.reads("V = 'max(0, min(v(VDD), 1e4*(v(inp) - V(INN)))) + v(a, b[3]) + inv(x) + v(x1.n) + v(@n)'"),
                         ["VDD", "inp", "INN", "a", "b[3]"])
        for value, want in (("'1e4*(v(inp) - v(INN)) + v(VDD)'", []),      # the case of the name does not matter to a simulator
                            ("1", ["INP: a pin of the cell that nothing in it is connected to",
                                   "INN: a pin of the cell that nothing in it is connected to",
                                   "VDD: a pin of the cell that nothing in it is connected to"])):
            s = self.sheet()                 # a cell that is one behavioural source: no terminal sits on its inputs
            for y, name in ((-100, "INP"), (-60, "INN"), (-20, "VDD")):
                s.pin("ipin", -300, y, name)
            b = s.inst("devices/vsource", "B1", 0, 0, value=value)
            s.gnd(*b["m"])
            s.wire(*b["p"], 100, -30)
            s.pin("opin", 100, -30, "OUT")
            self.assertEqual(_found(s, self.cache), want)
        s = self.sheet()                     # a net the expression alone names is no finding of its own
        b = s.inst("devices/vsource", "B1", 0, 0, value="v(nowhere)")
        s.gnd(*b["m"])
        s.lab(*b["p"], "X")
        s.lab(*s.inst("devices/res", "R1", 200, 0)["P"], "Y")
        path = s.write(os.path.join(self.d, "b.sch"))
        self.assertEqual(erc.check(path, self.cache), ["B1 p: the only connection of net X", "R1 P: the only connection of net Y",
                                                       "R1 M: the only connection of an unnamed net"])
        # in the deck a read counts too: Y has one terminal and one reader there, X has two terminals,
        # and Z (one terminal, read by B2) is not reported from the deck
        for text in ("B1 X 0 V = 'v(y)'\nR1 Y net1 1\nR2 X 0 1\n",
                     "B1 X 0 V = '2*v(y)'\nR1 Y net1 1\nR2 X 0 1\nR3 Z 0 1\nB2 Q 0 V = 'v(z)'\nR4 Q 0 1\n"):
            self.assertEqual(erc.check(path, self.cache, _deck(text)), ["R1 M: the only connection of an unnamed net"])
        self.assertEqual(erc.check(path, self.cache, _deck("B1 X 0 V = 1\nR1 Y net1 1\nR2 X 0 1\nR3 Z 0 1\n"))[-1],
                         "R3: the only connection of net Z in the netlist (not seen on the sheet)")

    def test_a_cell_whose_body_the_simulation_supplies(self):
        s = self.sheet()
        self.tapped(s)
        s.bus(s.tap(120, 0, "[7:5]")["tap"], (130, -50))
        s.noconn(130, -50, 3)
        path = s.write(os.path.join(self.d, "top.sch"))
        deck = _deck("xadc CODE T[7] T[6] T[5] T[4] T[3] T[2] T[1] T[0] conv\nxload T[4] T[3] T[2] T[1] T[0] load5\nVCODE CODE 0 13\n"
                     ".subckt conv VIN D[7] D[6]\n.ends\n.subckt load5 T[4] T[3]\nR1 T[4] T[3] 1\n.ends\n")
        plain = ["conv: an empty body in the netlist (a symbol with no schematic behind it)"]
        self.assertEqual(erc.check(path, self.cache, deck), plain)
        self.assertEqual(erc.check(path, self.cache, deck, ["CONV"]), [])
        _touch(os.path.join(self.d, "lib", "conv.va"))
        self.assertEqual(erc.check(path, self.cache, deck),
                         ["conv: an empty body in the netlist: no schematic, and its Verilog-A file is not in this deck "
                          "(if the simulation supplies the body, name the cell under external in xsch.ini)"])
        with open(os.path.join(self.d, "xsch.ini"), "w") as f:
            f.write("[xsch]\nexternal = conv other\n")
        with _env(XSCH_CONFIG=os.path.join(self.d, "xsch.ini")):
            self.assertEqual(config.load().external, ["conv", "other"])
            dk = os.path.join(self.d, "top.spice")
            with open(dk, "w") as f:
                f.write("xadc CODE T[7] T[6] T[5] T[4] T[3] T[2] T[1] T[0] conv\nxload T[4] T[3] T[2] T[1] T[0] load5\n"
                        "VCODE CODE 0 13\n.subckt conv VIN D[7]\n.ends\n")
            rc, out = _run("erc", path, "--lib", self.d, "--deck", dk)
        self.assertEqual((rc, out), (0, "no findings\n"))
        self.assertEqual(erc.veriloga_of(os.path.join(self.d, "lib", "load5.sym")), None)

    def test_auto_names_of_open_buses_and_no_connects(self):
        deck = _deck("x1 A net1_7 net1_6 net2 net3_0 net4 conv\n* noconn #net1\n* noconn #net4\n"
                     ".subckt conv A B C D E F\nR1 A net9 1\n.ends\n")
        self.assertEqual(deck.noconn, ["#net1", "#net4"])
        self.assertEqual(check.auto_named_nets(deck, include_subckts=True), {"top": ["net2", "net3_0"], "conv": ["net9"]})
