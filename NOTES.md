# Parser notes — scope, correctness, coverage

## Audit method
`scripts/analyze.py` runs the parser over a whole project and checks, per file,
that lexer token counts (`function`/`#define`, `#macro`, `enum`) equal the
extracted symbol counts (any mismatch is a lexer/scanner divergence), then
tallies coverage. Run it on your own project: `python scripts/analyze.py --root <p>`.

## Correctness
Validated on a large real GameMaker **2022 LTS** project (~2,800 `.gml`, ~7k
symbols): **0** invariant mismatches, **0** crashes. Hardened over **two
adversarial verification rounds** (features + edge cases); `tests/` locks the 17
prior bug-fixes plus 17 feature/edge cases.

## What is captured
- Named **functions**, **constructors** (+parent), **methods**, **static methods**
  (with `owner:`), and top-level bindings.
- **`#define`** old-style / extension functions.
- **JSDoc**: a contiguous, line-leading `///` block immediately above a declaration
  → `doc` (from `@description`/`@desc` and bare lines) and `params` (`@param`/`@arg`,
  stripping `{type}`/`[]`). A trailing `///` on a code line is not a doc; a code or
  blank line between the block and the declaration breaks association.
- **Enums** and **enum member values** (`A = 1 << 3` → value `"1 << 3"`).
- **`#macro`**, including **config-scoped** (`#macro Release:NAME` → name `NAME`,
  `config` = `Release`), so build-config variants no longer collide.
- **globals** (`globalvar`, first `global.x =`).
- **Create-event instance fields**: top-level `x = …` in `objects/<o>/Create_0.gml`
  → `field` owned by the object, excluding `var`/`static` locals (across comma
  lists and prior declarations), dotted/`global.` assignments, method bindings,
  and duplicates.

## `tags` format
`name <TAB> file <TAB> line;" <TAB> kind` + optional `owner:` / `config:` / `doc:`
extension fields. Kinds: `f` function · `C` constructor · `m` method/static ·
`d` macro · `g` enum · `e` enum member · `v` global · `i` instance field.

## Remaining / out of scope
- Only the FIRST `global.x` / instance-field assignment is recorded (later ones
  are re-uses).
- Anonymous callbacks and non-Create event bodies are not symbol-indexed.
- No call-graph or type inference — this is a fast symbol/structure index, not a
  GML compiler.
