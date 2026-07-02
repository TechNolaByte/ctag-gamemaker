#!/usr/bin/env python3
"""Regression tests for the 17 adversarially-confirmed parser bugs.
Each case asserts the parser now matches the contract."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gmlindex


def S(code, dialect):
    return {(x["name"], x["kind"], x["owner"]) for x in gmlindex.get_parser(dialect)(code)}


def syms(code, dialect):
    return gmlindex.get_parser(dialect)(code)


CASES = [
    ("1 template nested-string '}'",
     'x = $"{"}"}";\nfunction foo() {}', "2026", {("foo", "function", None)}),
    ("2 template nested-string call arg",
     'name = $"{ obj.get("}") }";\nhandler = function() {};', "2026",
     {("handler", "method", None)}),
    ("3 template nested-string + tail",
     'msg = $"{ "a}b" } tail";\nfunction realfunc() {}', "2026",
     {("realfunc", "function", None)}),
    ("4 multi-declarator var (2022)",
     'var a = 0, make = function() { return 1; };', "2022", set()),
    ("4b multi-declarator var (2026)",
     'var a = 0, make = function() { return 1; };', "2026", set()),
    ("4c two function declarators",
     'var f = function() {}, g = function() {};', "2022", set()),
    ("5 global.x = function (no double emit)",
     'global.doThing = function() { return 2; };', "2022",
     {("doThing", "global", None)}),
    ("6 nested method owner = outer function",
     'function Outer() {\n mid = function() {\n cb = function() {};\n };\n}', "2022",
     {("Outer", "function", None), ("mid", "method", "Outer"), ("cb", "method", "Outer")}),
    ("7 nested method owner = constructor",
     'function Reg() constructor {\n static build = function() {\n handler = function() {};\n };\n}', "2022",
     {("Reg", "constructor", None), ("build", "static_method", "Reg"), ("handler", "method", "Reg")}),
    ("8 #region backslash label",
     '#region assets\\\nfunction LoadAssets() {}\n#endregion\n', "2022",
     {("LoadAssets", "function", None)}),
    ("9 #endregion backslash label",
     '#region A\n#endregion \\\nfunction AfterFold() {}\n', "2022",
     {("AfterFold", "function", None)}),
    ("10 global.x == comparison (no global)",
     'global.state == 1;', "2022", set()),
    ("12 grid[#i,j] accessor same line",
     'val = grid[#i, j]; foo = function() { return 1; };', "2022",
     {("foo", "method", None)}),
    ("13 template nested-string brace",
     'a = $"{ "}" }";\nfoo = function() {};', "2026", {("foo", "method", None)}),
    ("14 template string(\"}\") interpolation",
     'msg = $"count: {string("}")} done"\nfunction realfunc() {}', "2026",
     {("realfunc", "function", None)}),
    ("15 template string(\"{\") interpolation",
     'label = $"open: {string("{")} close"\nfunction after() {}', "2026",
     {("after", "function", None)}),
    ("17 #region a-backslash realworld",
     '#region a\\\nfunction foo() {}\n', "2022", {("foo", "function", None)}),
]


def main():
    ok = True
    for label, code, dialect, expected in CASES:
        got = S(code, dialect)
        if got != expected:
            ok = False
            print("FAIL", label)
            print("   expected:", sorted(expected, key=str))
            print("   got     :", sorted(got, key=str))
        else:
            print("pass ", label)

    s11 = syms('if (global.x == 1) exit;\nglobal.x = 2;', "2022")
    g = [x for x in s11 if x["name"] == "x" and x["kind"] == "global"]
    if len(g) == 1 and g[0]["line"] == 2:
        print("pass  11 global.x line == 2")
    else:
        ok = False
        print("FAIL 11 global.x:", s11)

    s16 = syms('a = $"x \\\n y"\nfunction foo() {}', "2026")
    f = [x for x in s16 if x["name"] == "foo"]
    if f and f[0]["line"] == 3:
        print("pass  16 foo line == 3 after template line-continuation")
    else:
        ok = False
        print("FAIL 16 foo line:", s16)

    print("\n" + ("ALL BUG-FIX TESTS PASS" if ok else "SOME BUG-FIX TESTS FAILED"))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
