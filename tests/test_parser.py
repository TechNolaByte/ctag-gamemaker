#!/usr/bin/env python3
"""Fixture test: every symbol kind + tricky lexing, both dialects."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gmlindex

SRC = (Path(__file__).parent / "fixtures" / "fixture.gml").read_text(encoding="utf-8")

EXPECTED = {
    ("MAX_HP", "macro", None),
    ("PLATFORM_NAME", "macro", None),
    ("LONG_MACRO", "macro", None),
    ("g_alpha", "global", None),
    ("g_beta", "global", None),
    ("Color", "enum", None),
    ("Red", "enum_member", "Color"),
    ("Green", "enum_member", "Color"),
    ("Blue", "enum_member", "Color"),
    ("TargetPosition", "constructor", None),
    ("reach", "static_method", "TargetPosition"),
    ("label", "static_method", "TargetPosition"),
    ("Derived", "constructor", None),
    ("make_thing", "function", None),
    ("handler", "method", "make_thing"),
    ("on_click", "method", None),
    ("session", "global", None),
    ("documented_fn", "function", None),
    ("legacy_script", "function", None),
}
FORBIDDEN_NAMES = {
    "ignored_a", "ignored_b", "IgnoredEnum", "IGNORED_MACRO", "not_real",
    "Nope", "o", "cb", "local_fn", "X", "A", "extra",
}


def as_set(syms):
    return {(s["name"], s["kind"], s["owner"]) for s in syms}


def check(dialect):
    syms = gmlindex.get_parser(dialect)(SRC)
    got = as_set(syms)
    names = {s["name"] for s in syms}
    missing, extra, bad = EXPECTED - got, got - EXPECTED, names & FORBIDDEN_NAMES
    ok = not missing and not extra and not bad
    print("=== dialect %s : %s ===" % (dialect, "PASS" if ok else "FAIL"))
    for label, s in (("MISSING", missing), ("UNEXPECTED", extra)):
        if s:
            print("  " + label + ":")
            for x in sorted(s, key=str):
                print("    ", x)
    if bad:
        print("  FORBIDDEN LEAKED:", sorted(bad))
    return ok


if __name__ == "__main__":
    ok = all(check(d) for d in ("2022", "2026"))
    print("\n" + ("ALL PASS" if ok else "FAILURES PRESENT"))
    sys.exit(0 if ok else 1)
