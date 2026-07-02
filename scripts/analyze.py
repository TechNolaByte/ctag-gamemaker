#!/usr/bin/env python3
"""Read-only audit of the parser against a real GML project.

Two things:
  1. INVARIANTS -- for each file, the number of `function <id>`, `#macro`, and
     `enum <id>` tokens the LEXER sees must equal the number of matching symbols
     the SCANNER emits. Any mismatch is a real divergence worth investigating.
  2. COVERAGE stats -- how often constructs the indexer approximates or ignores
     actually occur (anonymous callbacks, enum member values, config macros,
     JSDoc), to prioritise future improvements.

Usage: python analyze.py --root <project> [--dialect auto|2022|2026]
"""
import argparse
import collections
import os
import sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--root", default=".")
ap.add_argument("--dialect", default="auto")
args = ap.parse_args()
root = Path(args.root).resolve()

# import the vendored package (root/.claude-index/gmlindex) or a sibling one
sys.path.insert(0, str(root / ".claude-index"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gmlindex
from gmlindex import core

dialect = core.detect_dialect(root) if args.dialect == "auto" else args.dialect
templates = dialect == "2026"
print("dialect: %s" % dialect)

files = sorted(root.rglob("*.gml"))
by_kind = collections.Counter()
named_mismatch, macro_mismatch, enum_mismatch = [], [], []
zero_symbol, dup_names = [], []
anon_funcs = enum_value_members = config_macros = jsdoc_files = 0
total_syms = 0

for f in files:
    rel = os.path.relpath(f, root).replace("\\", "/")
    text = f.read_text(encoding="utf-8-sig", errors="replace")
    toks = core.tokenize(text, templates)
    syms = core.scan(toks)
    total_syms += len(syms)
    for s in syms:
        by_kind[s["kind"]] += 1

    n = len(toks)
    tok_named = tok_macro = tok_enum = 0
    in_enum = enum_depth = 0
    for i, t in enumerate(toks):
        if t[0] == "id" and t[1] == "function":
            nx = toks[i + 1] if i + 1 < n else None
            if nx and nx[0] == "id":
                tok_named += 1
            elif nx and nx[0] == "op" and nx[1] == "(":
                anon_funcs += 1
        elif t[0] == "define":                 # #define NAME -> a function symbol
            tok_named += 1
        elif t[0] == "macro":
            tok_macro += 1
            first = t[1].split()[0] if t[1].split() else ""
            if ":" in first:
                config_macros += 1
        elif t[0] == "id" and t[1] == "enum" and i + 1 < n and toks[i + 1][0] == "id":
            tok_enum += 1

    ex_named = sum(1 for s in syms if s["kind"] in ("function", "constructor"))
    ex_macro = sum(1 for s in syms if s["kind"] == "macro")
    ex_enum = sum(1 for s in syms if s["kind"] == "enum")
    if tok_named != ex_named:
        named_mismatch.append((rel, tok_named, ex_named))
    if tok_macro != ex_macro:
        macro_mismatch.append((rel, tok_macro, ex_macro))
    if tok_enum != ex_enum:
        enum_mismatch.append((rel, tok_enum, ex_enum))

    if not syms and text.strip():
        zero_symbol.append((rel, len(text)))
    names = [s["name"] for s in syms]
    dups = [x for x, c in collections.Counter(names).items() if c > 1]
    if dups:
        dup_names.append((rel, dups[:5]))

    if "///" in text:
        jsdoc_files += 1
    # enum member values: count '=' at brace depth 1 inside an enum body
    # (approx via tokens)
    depth = 0
    saw_enum = False
    for i, t in enumerate(toks):
        if t[0] == "id" and t[1] == "enum":
            saw_enum = True
        if t[0] == "op" and t[1] == "{":
            depth += 1
        elif t[0] == "op" and t[1] == "}":
            depth -= 1
            if depth == 0:
                saw_enum = False
        elif saw_enum and depth == 1 and t[0] == "op" and t[1] == "=":
            enum_value_members += 1


def show(title, rows, fmt):
    print("\n== %s (%d) ==" % (title, len(rows)))
    for r in rows[:15]:
        print("  " + fmt(r))
    if len(rows) > 15:
        print("  ... +%d more" % (len(rows) - 15))


print("\nfiles: %d   symbols: %d" % (len(files), total_syms))
print("by kind:", dict(by_kind))
print("\nINVARIANT MISMATCHES (lexer vs scanner) -- these are potential bugs:")
show("named function mismatch (tok vs extracted)", named_mismatch,
     lambda r: "%s  tokens=%d extracted=%d" % r)
show("macro mismatch", macro_mismatch, lambda r: "%s  tokens=%d extracted=%d" % r)
show("enum mismatch", enum_mismatch, lambda r: "%s  tokens=%d extracted=%d" % r)
show("zero-symbol non-empty files", zero_symbol, lambda r: "%s  (%d bytes)" % r)
show("files with duplicate symbol names", dup_names, lambda r: "%s  %s" % r)
print("\nCOVERAGE SIGNALS:")
print("  anonymous functions (callbacks/IIFE, not indexed by design):", anon_funcs)
print("  enum members with explicit '= value' (value captured):", enum_value_members)
print("  config-scoped macros '#macro X:Y' (config field captured):", config_macros)
print("  files containing '///' JSDoc (captured for adjacent decls):", jsdoc_files)
