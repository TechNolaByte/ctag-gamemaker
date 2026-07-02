# Parser notes — scope, correctness, and improvement backlog

## Audit method
`scripts/analyze.py` runs the parser over an entire project and checks, per file,
that the number of `function <id>`, `#macro`, and `enum <id>` tokens the **lexer**
sees equals the number of matching symbols the **scanner** emits (any mismatch is
a real lexer/scanner divergence), then tallies how often constructs the indexer
approximates or ignores actually occur. Run it against your own project with:

```
python scripts/analyze.py --root <project>
```

## Correctness
Validated against a large real-world GameMaker **2022 LTS** project
(~2,800 `.gml` files, ~6,600 symbols):

- **0** named-function / macro / enum invariant mismatches.
- **0** crashes.
- The 17 adversarial edge cases in `tests/test_bugs.py` all pass.

On real code the lexer and scanner never disagree — the items below are about
**coverage** (indexing more), not correctness.

## Improvement backlog (prioritized)

1. **`#define` extension functions — real miss, easy fix.**
   Old-style / extension `.gml` files declare functions with `#define name`
   (they can hold several such definitions). The lexer currently treats `#define`
   as a bare directive and drops the name, so those functions aren't indexed. Fix:
   emit a `function` symbol for `#define <id>` and attribute the following body to
   it until the next `#define`.

2. **JSDoc doc-comments — highest value.**
   `///`-style `@description` / `@param` / `@func` / `@arg` comments above a
   declaration carry intent and signatures (in the reference project ~30% of files
   had them). Associating a leading `///` block with the next declaration would let
   the index answer "what does X do / what are its args" without opening the file.

3. **Enum member values are dropped.**
   `enum E { A = 2, B = 1 << 3 }` records `A`/`B` but not their value expressions;
   capturing them helps for bitflag / id lookups.

4. **Config-scoped macros collapse.**
   `#macro NAME …` and `#macro Config:NAME …` both index as `NAME`, producing
   duplicate tags. Preserve the config qualifier (tag name `Config:NAME`, or a
   `config:` field) so variants are distinguishable.

5. **Object *event* code is unindexed (about half the files in a typical project).**
   Event handlers (`Create_0.gml`, `Step_1.gml`, `Alarm_0.gml`, …) hold behaviour
   but declare no top-level symbols, so `tags` can't point inside them
   (`PROJECT_INDEX.md` still lists *which* events each object implements). Options,
   by ambition: index instance-variable assignments in `Create` events; capture
   `#region` names as coarse sub-headings; or record event sizes/summaries.

6. **Anonymous functions unindexed.**
   Intentional (callbacks/IIFEs aren't public symbols), but a few assign to keys
   the method heuristic doesn't catch (`arr[i] = function`, `map[? "k"] = function`).
   Low priority.

## Confirmed non-issues (by design)
- Local `var` closures, function parameters (incl. function-valued defaults),
  non-function struct fields, and string/comment contents are not indexed.
- Duplicate symbol names within a file are usually legitimate: the same
  enum-member name in two different enums (disambiguated by the `owner:` field),
  or the config-macro variants in #4.
- Only the first `global.x = …` assignment is recorded (later ones are re-uses).

A fast symbol/structure index, not a full GML compiler; call-graphs and type
inference are out of scope.
