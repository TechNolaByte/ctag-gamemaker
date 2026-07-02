"""gmlindex -- reusable GameMaker Language (GML) symbol indexer for Claude Code.

Two dialect parsers over a shared engine:
  parser_lts2022  -- GameMaker 2022 LTS   (`$FF00FF` hex colour, no templates)
  parser_lts2026  -- GameMaker 2026        (`$"hp {n}"` template strings, etc.)

`core` holds the tokenizer engine, declaration scanner, .yyp/.yy resource map,
incremental index state, and emitters (tags + PROJECT_INDEX.md).
"""
from .core import scan, tokenize, get_parser, detect_dialect, main

__all__ = ["scan", "tokenize", "get_parser", "detect_dialect", "main"]
__version__ = "1.0.0"
