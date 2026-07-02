#!/usr/bin/env python3
"""Tests for the backlog features: #define, JSDoc, enum values, config macros,
and Create-event instance fields."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gmlindex
from gmlindex import core

ok = True


def check(name, cond, detail=""):
    global ok
    print(("pass " if cond else "FAIL ") + name + ("" if cond else "  " + detail))
    ok = ok and cond


def one(code, kind, dialect="2022"):
    return [s for s in gmlindex.get_parser(dialect)(code) if s["kind"] == kind]


# 1. #define extension function
d = one("#define ds_add_recycle\n  return argument0;\n", "function")
check("#define -> function symbol", len(d) == 1 and d[0]["name"] == "ds_add_recycle",
      str(d))

# 2. JSDoc description + params
syms = gmlindex.get_parser("2022")(
    "/// @description Does a thing with x.\n"
    "/// @param x   the input\n"
    "/// @param {real} y  another\n"
    "function do_thing(x, y) { return x; }\n")
f = [s for s in syms if s["name"] == "do_thing"][0]
check("JSDoc description captured", f.get("doc") == "Does a thing with x.", str(f.get("doc")))
check("JSDoc params captured", f.get("params") == ["x", "y"], str(f.get("params")))

# bare-line doc (no @tag) also becomes description
syms2 = gmlindex.get_parser("2022")("/// resets the timer\nfunction reset_timer() {}\n")
f2 = [s for s in syms2 if s["name"] == "reset_timer"][0]
check("bare /// line -> description", f2.get("doc") == "resets the timer", str(f2.get("doc")))

# banner (////+) is NOT a doc comment
syms3 = gmlindex.get_parser("2022")("//////////\nfunction after_banner() {}\n")
f3 = [s for s in syms3 if s["name"] == "after_banner"][0]
check("//// banner not treated as doc", "doc" not in f3, str(f3))

# 3. enum member values
em = one("enum E { A, B = 2, C = 1 << 3, D }", "enum_member")
vals = {s["name"]: s.get("value") for s in em}
check("enum values captured", vals == {"A": None, "B": "2", "C": "1 << 3", "D": None},
      str(vals))

# 4. config-scoped macro qualifier
mm = one("#macro DEBUG 0\n#macro RELEASE:DEBUG 1\n", "macro")
plain = [s for s in mm if s.get("config") is None]
cfg = [s for s in mm if s.get("config") == "RELEASE"]
check("config macro keeps name + config field",
      len(plain) == 1 and plain[0]["name"] == "DEBUG"
      and len(cfg) == 1 and cfg[0]["name"] == "DEBUG", str(mm))

# 5. Create-event instance fields (path-driven, via core.instance_fields)
fields = core.instance_fields(
    "hp = 100;\nspeed = 4;\nname = \"boss\";\n"
    "var local = 1;\nself.other = 2;\nstate = function() {};\nhp = 999;\n",
    "2022", "obj_enemy")
names = {(s["name"], s["kind"], s["owner"]) for s in fields}
check("instance fields captured (hp, speed, name)",
      names == {("hp", "field", "obj_enemy"), ("speed", "field", "obj_enemy"),
                ("name", "field", "obj_enemy")}, str(names))
check("instance fields exclude var/self./function/dup", "local" not in {s["name"] for s in fields}
      and "other" not in {s["name"] for s in fields}
      and "state" not in {s["name"] for s in fields}
      and len(fields) == 3, str(fields))

# --- fixes from the adversarial round ---
def doc_of(code, name, dialect="2022"):
    ss = [s for s in gmlindex.get_parser(dialect)(code) if s["name"] == name]
    return ss[0].get("doc") if ss else "<missing>"

check("trailing /// on code line not attached",
      doc_of("x = 1; /// note\nfunction foo() {}", "foo") is None)
check("trailing /// after } not leaked to next fn",
      doc_of("function a(){\n} /// note\nfunction b(){}", "b") is None)
check("code line breaks doc association",
      doc_of("/// real\nvar q = 1;\nfunction foo(){}", "foo") is None)

ev = {s["name"]: s.get("value") for s in
      one("enum E {\n A = 1 /// c\n , B = 2\n /// note\n , C = 3\n}", "enum_member")}
check("enum values ignore /// comments", ev == {"A": "1", "B": "2", "C": "3"}, str(ev))

f1 = {s["name"] for s in core.instance_fields("var a = 1, b = 2;\nhp = 100;", "2022", "o")}
check("comma-list var locals excluded", f1 == {"hp"}, str(f1))
f2 = {s["name"] for s in core.instance_fields("var hp = 1;\nhp = 2;\nspeed = 4;", "2022", "o")}
check("prior var-declared local excluded", f2 == {"speed"}, str(f2))
f3 = {s["name"] for s in core.instance_fields("var x;\nx = 5;\ny = 6;", "2022", "o")}
check("bare `var x;` then x= excluded", f3 == {"y"}, str(f3))

cm = one("#macro Release: \\\n    NAME 1", "macro")
check("config macro across line-continuation",
      len(cm) == 1 and cm[0]["name"] == "NAME" and cm[0].get("config") == "Release", str(cm))

print("\n" + ("ALL FEATURE TESTS PASS" if ok else "SOME FEATURE TESTS FAILED"))
sys.exit(0 if ok else 1)
