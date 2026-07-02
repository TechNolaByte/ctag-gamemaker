# GML project — working notes for Claude

This is a **GameMaker Studio 2 (GML)** project. A pre-built index lets you answer
structural questions without scanning every `.gml` file — use it FIRST, then fall
back to targeted `grep` for specifics.

## Read these first
- **`PROJECT_INDEX.md`** — resource map: objects (parent · sprite · which events
  they implement), scripts → the functions they define, plus enums, macros,
  globals. Start here for "where does X live" / "what does object Y do".
- **`tags`** — ctags-format symbol index, one line per symbol:
  `name <TAB> file <TAB> line;" <TAB> kind [<TAB> owner:Owner]`. Grep it to jump
  to a definition. Kinds: `f` function · `C` constructor · `m` method /
  static method · `d` macro · `g` enum · `e` enum member · `v` global.

## GameMaker specifics that make raw search misleading
- **Object behaviour lives in per-event files**, not one file: `Create_0.gml`,
  `Step_0.gml`, `Alarm_3.gml`, `Draw_64.gml` (Draw GUI), etc. `PROJECT_INDEX.md`
  lists which events each object implements.
- **A script's name is its file name**, but a file may define several top-level
  `function`s — use `tags`, not the filename.
- Constructor methods are `static m = function(){}` inside
  `function Name(...) constructor { }` (indexed as methods with `owner:Name`).

## Keeping the index fresh
Auto-maintained by the repo's **pre-commit hook** (re-parses only changed files).
To rebuild manually:

```
python .claude-index/gml_index.py --root . --rebuild
```

The dialect (GameMaker 2022 LTS vs 2026) is auto-detected from the `.yyp`; override
with `--dialect {2022,2026}`. Tooling: **gml-claude-index**.
