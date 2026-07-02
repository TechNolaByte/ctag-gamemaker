"""GameMaker 2022 LTS parser.

Lexer rules: `$` is only a hex-colour prefix (`$FF00FF`); there are no `$"..."`
template strings. Symbol extraction is the shared core.scan.
"""
from . import core

DIALECT = "2022"


def tokenize(src):
    return core.tokenize(src, templates=False)


def parse(text):
    return core.scan(tokenize(text))
