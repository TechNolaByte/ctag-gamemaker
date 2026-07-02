# gml-claude-index

A tiny, dependency-free indexer that makes large **GameMaker Studio 2 (GML)**
projects legible to Claude Code (and grep-friendly for humans) without rescanning
thousands of `.gml` files every time.

Per project it emits:

- **`PROJECT_INDEX.md`** — resource map from the `.yyp`/`.yy`: objects (parent,
  sprite, which events they implement), scripts → the functions they define,
  plus enums, macros and globals.
- **`tags`** — a ctags-format symbol index (`name<TAB>file<TAB>line;"<TAB>kind`).
- **`.claude-index/index.json`** — incremental state so a commit re-parses only
  the files that changed (never a full rebuild).
- **`CLAUDE.md`** — points Claude at the two indexes first.

A **pre-commit hook** keeps everything fresh incrementally.

## Two dialects, one scanner

GameMaker's lexer changed over time, so there are two parsers over a shared
declaration scanner (`gmlindex/`):

| module | dialect | key lexing difference |
| --- | --- | --- |
| `parser_lts2022` | GameMaker **2022 LTS** | `$FF00FF` is a hex colour literal |
| `parser_lts2026` | GameMaker **2026** | `$"hp {n}"` is an interpolated template string |

Only the lexer forks; symbol extraction is identical. The CLI auto-detects the
dialect from the project's `.yyp` IDEVersion (`--dialect {2022,2026,auto}`,
default `auto`).

## Install into a project

```powershell
# Windows (PowerShell)
scripts\install.ps1 -Project "C:\path\to\YourGame"     # the dir holding the .yyp
```
```bash
# Portable (Git Bash / macOS / Linux)
scripts/install.sh "/path/to/YourGame"
```

This vendors the tool into `<project>/.claude-index/`, installs the pre-commit
hook (scoped to that project's sub-path within the repo), seeds a `CLAUDE.md`,
and builds the first index. Review `PROJECT_INDEX.md` + `tags`, then commit.

## Manual use

```bash
python gml_index.py --root <project> --rebuild        # full index
python gml_index.py --root <project> --update <files> # reparse only these files
python gml_index.py --root <project> --emit           # re-emit from index.json
```

## `tags` kinds

`f` function · `C` constructor · `m` method / static method · `d` macro ·
`g` enum · `e` enum member · `v` global (`globalvar` / first `global.x =`).
Struct/constructor methods carry an `owner:` field.

## Tests

```bash
python tests/test_parser.py     # fixture: every symbol kind + tricky lexing
python tests/test_bugs.py       # 17 adversarially-found edge cases, locked in
```

## Scope

A fast **symbol/structure index**, not a full GML compiler. See `NOTES.md` for
what it intentionally does not capture and where it approximates. Stdlib
Python 3 only; no third-party dependencies.
