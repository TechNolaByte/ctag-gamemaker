"""GameMaker 2026 parser.

Lexer rules: adds `$"..."` interpolated template strings (GML 2023.8+), lexed as
one string token whose `{...}` interpolation (including nested string literals)
does not leak into brace-depth counting. `$FF00FF` is still a hex colour literal.
Symbol extraction is the shared core.scan, identical to 2022 -- only the lexer
differs, which is why the two dialects are separate, independently-evolvable
modules rather than one branchy function.
"""
from . import core

DIALECT = "2026"


def tokenize(src):
    return core.tokenize(src, templates=True)


def parse(text):
    return core.scan(tokenize(text))
