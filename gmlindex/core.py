#!/usr/bin/env python3
"""gmlindex.core -- shared engine for the GameMaker Language (GML) indexer.

Stdlib only, no third-party deps. This module holds the dialect-independent
machinery: the tokenizer engine, the declaration scanner, the .yyp/.yy resource
map, the incremental index state, and the emitters. The two dialect front-ends
live in sibling modules (`parser_lts2022`, `parser_lts2026`) and differ only in
how the lexer treats `$`: in 2022 LTS `$FF00FF` is a hex colour literal; in
2026 `$"hp {n}"` is an interpolated template string.

It produces three artifacts, all driven from a single incremental state file
(.claude-index/index.json) so a commit re-parses ONLY the files that changed:

  tags               ctags-format  symbol<TAB>file<TAB>line;"<TAB>kind  (greppable)
  PROJECT_INDEX.md   resource map from .yyp/.yy (objects/scripts/enums/macros)
  .claude-index/index.json   per-file content hash + extracted symbols (truth)

Run via the `gml_index.py` CLI wrapper; see that file / the repo README.
"""

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

# --------------------------------------------------------------------------- #
#  Tokenizer                                                                    #
# --------------------------------------------------------------------------- #

# A token is a 3-tuple: (kind, value, line)   kinds: id num str op macro
_ID_START = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_")
_ID_CHAR = _ID_START | set("0123456789")
_HEX = set("0123456789abcdefABCDEF")
# multi-char operators, so `==` is one token (not two `=`) -- see _tokenize
_OP2 = {"==", "!=", "<=", ">=", "&&", "||", "^^", "<<", ">>",
        "+=", "-=", "*=", "/=", "%=", "|=", "&=", "^=", "??", "++", "--"}
_OP3 = {"??="}


def _at_line_start(src, i):
    """True if src[i] is the first non-blank char on its physical line -- used to
    tell a real `#macro`/`#region` directive from a ds_grid accessor `[#...]`."""
    k = i - 1
    while k >= 0 and src[k] in " \t":
        k -= 1
    return k < 0 or src[k] == "\n"


def tokenize(src, templates=False):
    """Lex GML source into (kind, value, line) tuples, dropping whitespace and
    comments. Strings collapse to a single ('str', '', line) token and #macro
    directives to ('macro', 'NAME rest-of-line', line) so that later brace /
    paren counting is never fooled by text inside strings or comments.

    `templates` enables GML 2023.8+ `$"..."` interpolated template strings (the
    2026 dialect). In 2022 LTS it is False, so `$` is only a hex-colour prefix."""
    toks = []
    i, n, line = 0, len(src), 1
    template = templates
    while i < n:
        c = src[i]
        if c == "\n":
            line += 1
            i += 1
            continue
        if c in " \t\r\f\v":
            i += 1
            continue
        # line comment -- `///` doc comments are preserved as ('doc', text, line);
        # plain `//` and `////`+ banner rules are dropped.
        if c == "/" and i + 1 < n and src[i + 1] == "/":
            doc = (i + 2 < n and src[i + 2] == "/"
                   and not (i + 3 < n and src[i + 3] == "/")
                   and _at_line_start(src, i))   # trailing `///` on code is NOT doc
            j = i + (3 if doc else 2)
            ds = j
            while j < n and src[j] != "\n":
                j += 1
            if doc:
                toks.append(("doc", src[ds:j].strip(), line))
            i = j
            continue
        # block comment
        if c == "/" and i + 1 < n and src[i + 1] == "*":
            i += 2
            while i + 1 < n and not (src[i] == "*" and src[i + 1] == "/"):
                if src[i] == "\n":
                    line += 1
                i += 1
            i += 2
            continue
        # preprocessor: #macro / #region / #endregion -- ONLY when the '#' is
        # line-leading, so a ds_grid accessor `grid[#i, j]` is not mistaken for a
        # directive. Backslash line-continuation is a #macro-only feature.
        if c == "#" and _at_line_start(src, i):
            m = re.match(r"#([A-Za-z_]\w*)", src[i:])
            if m:
                directive = m.group(1)
                start = i + m.end()
                j = start
                while j < n:
                    if src[j] == "\n":
                        if directive == "macro" and src[j - 1] == "\\":
                            j += 1
                            continue
                        break
                    j += 1
                body = re.sub(r"\\[ \t]*\r?\n[ \t]*", " ",
                              src[start:j]).strip().rstrip("\\").strip()
                if directive == "macro":
                    toks.append(("macro", body, line))
                elif directive == "define":       # old-style / extension function
                    toks.append(("define", body, line))
                line += src[start:j].count("\n")
                i = j
                continue
            # bare '#' at line start with no directive name: fall through as op
        # strings
        if c == '"':
            i, line = _scan_string(src, i, line, '"', escapes=True)
            toks.append(("str", "", line))
            continue
        if c == "@" and i + 1 < n and src[i + 1] in "\"'":
            q = src[i + 1]
            i, line = _scan_string(src, i + 1, line, q, escapes=False)
            toks.append(("str", "", line))
            continue
        if template and c == "$" and i + 1 < n and src[i + 1] == '"':
            i, line = _scan_template(src, i + 1, line)
            toks.append(("str", "", line))
            continue
        # numbers (incl. $hex colour in 2022, 0x / 0b, decimals)
        if c == "$":
            j = i + 1
            while j < n and src[j] in _HEX:
                j += 1
            toks.append(("num", src[i:j], line))
            i = j
            continue
        if c.isdigit() or (c == "." and i + 1 < n and src[i + 1].isdigit()):
            j = i
            if c == "0" and i + 1 < n and src[i + 1] in "xXbB":
                j = i + 2
                while j < n and src[j] in _HEX:
                    j += 1
            else:
                while j < n and (src[j].isdigit() or src[j] == "."):
                    j += 1
            toks.append(("num", src[i:j], line))
            i = j
            continue
        # identifiers / keywords
        if c in _ID_START:
            j = i
            while j < n and src[j] in _ID_CHAR:
                j += 1
            toks.append(("id", src[i:j], line))
            i = j
            continue
        # operators -- coalesce multi-char ones so `==` is not two `=` tokens
        if src[i:i + 3] in _OP3:
            toks.append(("op", src[i:i + 3], line))
            i += 3
            continue
        if src[i:i + 2] in _OP2:
            toks.append(("op", src[i:i + 2], line))
            i += 2
            continue
        toks.append(("op", c, line))
        i += 1
    return toks


def _scan_string(src, i, line, quote, escapes):
    """i points at the opening quote. Returns (index_after_close, line)."""
    n = len(src)
    i += 1
    while i < n:
        c = src[i]
        if c == "\\" and escapes and i + 1 < n:
            if src[i + 1] == "\n":
                line += 1
            i += 2
            continue
        if c == "\n":
            line += 1
        elif c == quote:
            return i + 1, line
        i += 1
    return i, line


def _scan_template(src, i, line):
    """Template string $"...": i points at the opening quote. Interpolation
    braces {..} are tracked so a '}' in an expression does not end the string,
    and a nested string literal inside an interpolation is consumed whole so its
    braces/quotes never affect depth (e.g. `$"{ string(\"}\") }"`)."""
    n = len(src)
    i += 1
    depth = 0
    while i < n:
        c = src[i]
        if c == "\\" and i + 1 < n:
            if src[i + 1] == "\n":
                line += 1
            i += 2
            continue
        if c == "\n":
            line += 1
        elif c == '"':
            if depth == 0:
                return i + 1, line
            i, line = _scan_string(src, i, line, '"', escapes=True)  # nested string
            continue
        elif c == "{":
            depth += 1
        elif c == "}":
            if depth:
                depth -= 1
        i += 1
    return i, line


# --------------------------------------------------------------------------- #
#  Declaration scanner                                                          #
# --------------------------------------------------------------------------- #

def _skip_parens(toks, k):
    """toks[k] must be '('. Return index just past the matching ')'."""
    depth = 0
    n = len(toks)
    while k < n:
        v = toks[k][1] if toks[k][0] == "op" else None
        if v == "(":
            depth += 1
        elif v == ")":
            depth -= 1
            if depth == 0:
                return k + 1
        k += 1
    return k


def _is_op(tok, ch):
    return tok[0] == "op" and tok[1] == ch


def _is_id(tok, word=None):
    return tok[0] == "id" and (word is None or tok[1] == word)


def _decl_keyword(toks, name_idx):
    """For a `NAME = function(...)` binding whose NAME is at `name_idx`, look
    left across any comma-separated declarator list to find the governing
    `var` / `static` keyword. Returns 'var', 'static', or None. Balanced
    (), [], {} groups in earlier declarator values are skipped so a struct or
    call in a prior declarator does not fool the scan."""
    k = name_idx - 1
    depth = 0
    while k >= 0:
        tkind, tval, _ = toks[k]
        if tkind == "op":
            if tval in (")", "]", "}"):
                depth += 1
            elif tval in ("(", "[", "{"):
                if depth == 0:
                    return None          # crossed an opening delimiter: not a stmt-level list
                depth -= 1
            elif depth == 0 and tval == ";":
                return None              # statement boundary
        elif depth == 0 and tkind == "id":
            if tval == "var":
                return "var"
            if tval == "static":
                return "static"
        k -= 1
    return None


def _parse_jsdoc(block):
    """Parse a contiguous `///` comment block (reading order) into
    (description, [param_names]). Bare lines and @description/@desc become the
    description; @param/@arg/@argument contribute parameter names."""
    desc, params = [], []
    for ln in block:
        s = ln.strip()
        if not s:
            continue
        m = re.match(r"@(\w+)\s*(.*)", s)
        if not m:
            desc.append(s)
            continue
        tag, rest = m.group(1).lower(), m.group(2).strip()
        if tag in ("description", "desc"):
            if rest:
                desc.append(rest)
        elif tag in ("param", "arg", "argument"):
            pm = re.match(r"(?:\{[^}]*\}\s*)?\[?([\w.]+)", rest)
            if pm:
                params.append(pm.group(1))
    return " ".join(desc).strip(), params


def scan(toks):
    """Emit symbol dicts {name, line, kind, owner}.

    kind in: function constructor method static_method macro enum enum_member
             global.  Anonymous `function(...)` and `var x = function(...)` emit
             NO symbol (nameless / local), but their braces are still tracked so
             owner attribution of surrounding methods stays correct."""
    n = len(toks)
    syms = []
    body_open = {}        # brace token-index -> owner name (or None) for a function body
    seen_globals = set()
    docs = {t[2]: t[1] for t in toks if t[0] == "doc"}   # source line -> /// text

    # ---- Pass A: recognise declarations; register each function body's '{' ----
    i = 0
    while i < n:
        kind, val, line = toks[i]

        if kind == "macro":
            m = re.match(r"(?:([A-Za-z_]\w*)\s*:\s*)?([A-Za-z_]\w*)", val)
            if m and m.group(2):
                sym = {"name": m.group(2), "line": line, "kind": "macro",
                       "owner": None, "decl_i": i}
                if m.group(1):
                    sym["config"] = m.group(1)   # #macro Config:NAME -> keep config
                syms.append(sym)
            i += 1
            continue

        if kind == "define":               # #define NAME  (extension function)
            m = re.match(r"([A-Za-z_]\w*)", val)
            if m:
                syms.append({"name": m.group(1), "line": line, "kind": "function",
                             "owner": None, "decl_i": i})
            i += 1
            continue

        if _is_id(toks[i], "function"):
            nxt = toks[i + 1] if i + 1 < n else None
            if nxt and _is_id(nxt):                        # function NAME (...)
                name, nline = nxt[1], nxt[2]
                j = i + 2
                after_params = j
                if j < n and _is_op(toks[j], "("):
                    j = _skip_parens(toks, j)
                    after_params = j
                fkind = "function"
                if j < n and _is_op(toks[j], ":"):         # : Parent(...) constructor
                    j += 1
                    if j < n and _is_id(toks[j]):
                        j += 1
                    if j < n and _is_op(toks[j], "("):
                        j = _skip_parens(toks, j)
                if j < n and _is_id(toks[j], "constructor"):
                    fkind = "constructor"
                    j += 1
                if j < n and _is_op(toks[j], "{"):
                    body_open[j] = name
                syms.append({"name": name, "line": nline, "kind": fkind,
                             "owner": None, "decl_i": i})
                i = after_params                            # skip param internals
                continue
            if nxt and _is_op(nxt, "("):                    # anonymous function (...)
                name, emit_kind, nline = None, None, line
                if i >= 2 and _is_op(toks[i - 1], "=") and _is_id(toks[i - 2]):
                    cand, nline = toks[i - 2][1], toks[i - 2][2]
                    if i >= 4 and _is_op(toks[i - 3], ".") and _is_id(toks[i - 4], "global"):
                        name = None          # global.x = function: already a global
                    else:
                        kw = _decl_keyword(toks, i - 2)
                        if kw == "var":
                            name = None                      # local closure: not a symbol
                        elif kw == "static":
                            name, emit_kind = cand, "static_method"
                        else:
                            name, emit_kind = cand, "method"
                j = _skip_parens(toks, i + 1)
                after_params = j
                if j < n and _is_op(toks[j], "{"):
                    body_open[j] = None      # method/anon body is never an owner itself
                if name is not None:
                    syms.append({"name": name, "line": nline, "kind": emit_kind,
                                 "owner": None, "decl_i": i})
                i = after_params
                continue

        if _is_id(toks[i], "enum") and i + 1 < n and _is_id(toks[i + 1]):
            ename, eline = toks[i + 1][1], toks[i + 1][2]
            syms.append({"name": ename, "line": eline, "kind": "enum",
                         "owner": None, "decl_i": i})
            j = i + 2
            if j < n and _is_op(toks[j], "{"):
                depth, expect, cur, valtoks, seen_eq = 0, True, None, [], False
                while j < n:
                    tk, tv, tl = toks[j]
                    if tk == "op" and tv == "{":
                        depth += 1
                    elif tk == "op" and tv == "}":
                        depth -= 1
                        if depth == 0:
                            break
                    elif depth == 1 and tk == "op" and tv == ",":
                        if cur is not None and valtoks:
                            cur["value"] = " ".join(valtoks)
                        cur, valtoks, seen_eq, expect = None, [], False, True
                    elif depth == 1 and tk == "op" and tv == "=" and cur and not seen_eq:
                        seen_eq = True
                    elif depth == 1 and seen_eq and tk != "doc":
                        valtoks.append(tv if tv else '""')
                    elif depth == 1 and expect and tk == "id":
                        cur = {"name": tv, "line": tl, "kind": "enum_member",
                               "owner": ename, "decl_i": j}
                        syms.append(cur)
                        expect = False
                    j += 1
                if cur is not None and valtoks:
                    cur["value"] = " ".join(valtoks)
            i += 1
            continue

        if _is_id(toks[i], "globalvar"):
            j = i + 1
            while j < n and _is_id(toks[j]):
                syms.append({"name": toks[j][1], "line": toks[j][2],
                             "kind": "global", "owner": None, "decl_i": j})
                j += 1
                if j < n and _is_op(toks[j], ","):
                    j += 1
                    continue
                break
            i += 1
            continue

        # global.NAME = ...   (record first assignment only)
        if _is_id(toks[i], "global") and i + 3 < n and _is_op(toks[i + 1], ".") \
                and _is_id(toks[i + 2]) and _is_op(toks[i + 3], "="):
            g = toks[i + 2][1]
            if g not in seen_globals:
                seen_globals.add(g)
                syms.append({"name": g, "line": toks[i + 2][2], "kind": "global",
                             "owner": None, "decl_i": i + 2})
            i += 1
            continue

        i += 1

    # ---- Pass B: attribute owners via a brace-depth scope stack ----
    decl_at = {}
    for s in syms:
        decl_at.setdefault(s["decl_i"], []).append(s)

    stack = []            # (name_or_None, depth_at_body_open)
    depth = 0
    for idx in range(n):
        for s in decl_at.get(idx, ()):
            if s["kind"] in ("method", "static_method"):
                for nm, _ in reversed(stack):
                    if nm is not None:
                        s["owner"] = nm
                        break
        if idx in body_open:
            stack.append((body_open[idx], depth))
        tok = toks[idx]
        if _is_op(tok, "{"):
            depth += 1
        elif _is_op(tok, "}"):
            depth -= 1
            while stack and stack[-1][1] >= depth:
                stack.pop()

    # ---- attach JSDoc: a contiguous /// block immediately above a declaration ----
    if docs:
        for s in syms:
            if s["kind"] not in ("function", "constructor", "method", "static_method"):
                continue
            block, k = [], s["line"] - 1
            while k in docs:
                block.append(docs[k])
                k -= 1
            if block:
                block.reverse()
                d, params = _parse_jsdoc(block)
                if d:
                    s["doc"] = d
                if params:
                    s["params"] = params

    for s in syms:
        s.pop("decl_i", None)
    return syms


def get_parser(dialect):
    """Return the dialect's parse(text) -> [symbols] function. The two parsers
    live in sibling modules so 2022 and 2026 lexing can evolve independently."""
    if str(dialect) == "2026":
        from .parser_lts2026 import parse
    else:
        from .parser_lts2022 import parse
    return parse


# --------------------------------------------------------------------------- #
#  Resource map  (.yyp / .yy)                                                   #
# --------------------------------------------------------------------------- #

_EVENT_TYPES = {
    0: "Create", 1: "Destroy", 2: "Alarm", 3: "Step", 4: "Collision",
    5: "Keyboard", 6: "Mouse", 7: "Other", 8: "Draw", 9: "KeyPress",
    10: "KeyRelease", 11: "Trigger", 12: "CleanUp", 13: "Gesture",
}
# friendlier labels for the common numbered sub-events
_EVENT_LABEL = {
    ("Step", 0): "Step", ("Step", 1): "Begin Step", ("Step", 2): "End Step",
    ("Draw", 0): "Draw", ("Draw", 64): "Draw GUI", ("Draw", 65): "Resize",
    ("Draw", 72): "Draw Begin", ("Draw", 73): "Draw End",
    ("Draw", 74): "Draw GUI Begin", ("Draw", 75): "Draw GUI End",
    ("Draw", 76): "Pre Draw", ("Draw", 77): "Post Draw",
    ("Other", 2): "Game Start", ("Other", 3): "Game End",
    ("Other", 4): "Room Start", ("Other", 5): "Room End",
    ("Other", 7): "Animation End", ("Other", 62): "Async - HTTP",
}


def _load_gm_json(path):
    """GameMaker .yy/.yyp are JSON with trailing commas. Strip those, then parse
    with the stdlib json module."""
    txt = Path(path).read_text(encoding="utf-8-sig")
    txt = re.sub(r",(\s*[}\]])", r"\1", txt)
    return json.loads(txt)


def event_filename(ev):
    t = _EVENT_TYPES.get(ev.get("eventType"), "Event%s" % ev.get("eventType"))
    return "%s_%s.gml" % (t, ev.get("eventNum", 0))


def event_label(ev):
    t = _EVENT_TYPES.get(ev.get("eventType"), "?")
    num = ev.get("eventNum", 0)
    lbl = _EVENT_LABEL.get((t, num))
    if lbl:
        return lbl
    if num:
        return "%s %s" % (t, num)
    return t


def build_resource_map(project_root, yyp_path):
    """Return a dict describing objects/scripts/rooms/etc for PROJECT_INDEX.md."""
    root = Path(project_root)
    data = _load_gm_json(yyp_path)
    resmap = {"objects": [], "scripts": [], "rooms": [], "sprites": [],
              "shaders": [], "other": []}
    for entry in data.get("resources", []):
        node = entry.get("id", entry)
        rel = node.get("path", "")
        name = node.get("name", "")
        if not rel:
            continue
        top = rel.split("/", 1)[0]
        if top == "objects":
            resmap["objects"].append(_object_info(root, rel, name))
        elif top == "scripts":
            resmap["scripts"].append({"name": name, "path": rel})
        elif top == "rooms":
            resmap["rooms"].append({"name": name, "path": rel})
        elif top == "sprites":
            resmap["sprites"].append({"name": name, "path": rel})
        elif top == "shaders":
            resmap["shaders"].append({"name": name, "path": rel})
        else:
            resmap["other"].append({"name": name, "path": rel, "type": top})
    return resmap


def _object_info(root, rel, name):
    info = {"name": name, "path": rel, "parent": None, "sprite": None, "events": []}
    try:
        d = _load_gm_json(root / rel)
    except Exception:
        return info
    p = d.get("parentObjectId")
    if isinstance(p, dict):
        info["parent"] = p.get("name")
    s = d.get("spriteId")
    if isinstance(s, dict):
        info["sprite"] = s.get("name")
    for ev in d.get("eventList", []):
        info["events"].append({"file": event_filename(ev), "label": event_label(ev)})
    return info


# --------------------------------------------------------------------------- #
#  Index state + emitters                                                       #
# --------------------------------------------------------------------------- #

INDEX_DIR = ".claude-index"
INDEX_FILE = os.path.join(INDEX_DIR, "index.json")
TAGS_FILE = "tags"
PROJECT_INDEX_FILE = "PROJECT_INDEX.md"


def _sha(path):
    h = hashlib.sha1()
    h.update(Path(path).read_bytes())
    return h.hexdigest()


def _rel(root, path):
    return os.path.relpath(path, root).replace("\\", "/")


def instance_fields(text, dialect, owner):
    """Top-level `name = <expr>` assignments in an object's Create event -> the
    object's instance variables (kind 'field'). Excludes locals (var/static, in
    any declarator form), dotted / global assignments, method bindings
    (`= function`), and duplicates. First assignment of each name only."""
    toks = tokenize(text, dialect == "2026")
    n = len(toks)

    # pass 1: every name declared local by var/static (any declarator form),
    # so a later plain `name = ...` to that local is not mistaken for a field.
    locals_ = set()
    i = 0
    while i < n:
        if toks[i][0] == "id" and toks[i][1] in ("var", "static"):
            j = i + 1
            while j < n and toks[j][0] == "id":
                locals_.add(toks[j][1])
                j += 1
                d = 0
                while j < n:                    # skip this declarator's value
                    tk, tv = toks[j][0], toks[j][1]
                    if tk == "op" and tv in "([{":
                        d += 1
                    elif tk == "op" and tv in ")]}":
                        d -= 1
                    elif d == 0 and tk == "op" and tv in ",;":
                        break
                    j += 1
                if j < n and toks[j][1] == ",":
                    j += 1
                    continue                    # next declarator in the list
                break
        i += 1

    # pass 2: top-level `name = <expr>` assignments -> instance fields
    out, seen, depth = [], set(), 0
    for i in range(n):
        k, v, ln = toks[i]
        if k == "op" and v == "{":
            depth += 1
        elif k == "op" and v == "}":
            depth -= 1
        elif depth == 0 and k == "id" and i + 1 < n and _is_op(toks[i + 1], "="):
            prev = toks[i - 1] if i > 0 else None
            nxt2 = toks[i + 2] if i + 2 < n else None
            if prev and _is_op(prev, "."):
                continue                        # a.b = ...
            if nxt2 and _is_id(nxt2, "function"):
                continue                        # method binding, handled by scan()
            if v in locals_ or v in seen:
                continue
            seen.add(v)
            out.append({"name": v, "line": ln, "kind": "field", "owner": owner})
    return out


def load_index(root):
    p = Path(root) / INDEX_FILE
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"dialect": "2022", "files": {}}


def save_index(root, index):
    (Path(root) / INDEX_DIR).mkdir(parents=True, exist_ok=True)
    (Path(root) / INDEX_FILE).write_text(
        json.dumps(index, indent=1, sort_keys=True), encoding="utf-8")


def index_file(root, path, dialect):
    text = Path(path).read_text(encoding="utf-8-sig", errors="replace")
    syms = get_parser(dialect)(text)
    m = re.match(r"objects/([^/]+)/Create_0\.gml$", _rel(root, path))
    if m:                                       # object Create event -> instance vars
        syms = syms + instance_fields(text, dialect, m.group(1))
    return {"hash": _sha(path), "symbols": syms}


def rebuild(root, dialect):
    root = Path(root)
    index = {"dialect": dialect, "files": {}}
    gml = sorted(root.rglob("*.gml"))
    for i, f in enumerate(gml, 1):
        index["files"][_rel(root, f)] = index_file(root, f, dialect)
        if i % 250 == 0:
            print("  parsed %d/%d" % (i, len(gml)), file=sys.stderr)
    save_index(root, index)
    print("rebuilt index: %d files, %d symbols" % (
        len(index["files"]),
        sum(len(v["symbols"]) for v in index["files"].values())))
    return index


def update(root, files, dialect):
    """Incrementally patch the index for the given files only (drop deleted)."""
    root = Path(root)
    index = load_index(root)
    dialect = index.get("dialect", dialect)
    index["dialect"] = dialect
    changed = 0
    for f in files:
        p = Path(f)
        rel = _rel(root, p) if p.is_absolute() else str(f).replace("\\", "/")
        abs_p = root / rel
        if not abs_p.exists():
            if rel in index["files"]:
                del index["files"][rel]
                changed += 1
            continue
        if not rel.endswith(".gml"):
            continue
        rec = index_file(root, abs_p, dialect)
        if index["files"].get(rel, {}).get("hash") != rec["hash"]:
            index["files"][rel] = rec
            changed += 1
    save_index(root, index)
    print("updated %d file(s) in index" % changed)
    return index


_TAG_KIND = {
    "function": "f", "constructor": "C", "method": "m", "static_method": "m",
    "macro": "d", "enum": "g", "enum_member": "e", "global": "v", "field": "i",
}


def emit_tags(root, index):
    lines = []
    for rel, rec in index["files"].items():
        for s in rec["symbols"]:
            ext = ""
            if s.get("owner"):
                ext += "\towner:" + s["owner"]
            if s.get("config"):
                ext += "\tconfig:" + s["config"]
            if s.get("doc"):
                ext += "\tdoc:" + " ".join(s["doc"].split())[:120]
            lines.append("%s\t%s\t%d;\"\t%s%s" % (
                s["name"], rel, s["line"], _TAG_KIND.get(s["kind"], "x"), ext))
    lines.sort()
    header = [
        "!_TAG_FILE_FORMAT\t2\t/extended/",
        "!_TAG_FILE_SORTED\t1\t/sorted/",
        "!_TAG_PROGRAM_NAME\tgml_index.py\t//",
    ]
    (Path(root) / TAGS_FILE).write_text(
        "\n".join(header + lines) + "\n", encoding="utf-8")
    return len(lines)


def emit_project_index(root, index, dialect):
    root = Path(root)
    yyps = list(root.glob("*.yyp"))
    resmap = None
    proj_name = root.name
    if yyps:
        try:
            proj_name = _load_gm_json(yyps[0]).get("name") or proj_name
        except Exception:
            pass
        try:
            resmap = build_resource_map(root, yyps[0])
        except Exception as e:
            print("warning: resource map failed: %s" % e, file=sys.stderr)

    funcs_by_file = {}
    all_macros, all_enums, all_globals = [], [], []
    enum_members = {}
    n_fields = n_docs = 0
    for rel, rec in index["files"].items():
        for s in rec["symbols"]:
            if s["kind"] in ("function", "constructor"):
                funcs_by_file.setdefault(rel, []).append(s)
                if s.get("doc"):
                    n_docs += 1
            elif s["kind"] == "macro":
                all_macros.append((s["name"], rel, s["line"]))
            elif s["kind"] == "enum":
                all_enums.append((s["name"], rel, s["line"]))
            elif s["kind"] == "enum_member":
                enum_members.setdefault(s["owner"], []).append(s)
            elif s["kind"] == "global":
                all_globals.append((s["name"], rel, s["line"]))
            elif s["kind"] == "field":
                n_fields += 1

    out = []
    w = out.append
    total_syms = sum(len(v["symbols"]) for v in index["files"].values())
    w("# Project index — %s\n" % proj_name)
    w("> Auto-generated by `.claude-index/gml_index.py` (GML dialect **%s**). "
      "Do not edit by hand; the pre-commit hook regenerates it.\n" % dialect)
    w("**Totals:** %d GML files · %d symbols · %d macros · %d enums · %d globals "
      "· %d fields · %d documented\n"
      % (len(index["files"]), total_syms, len(all_macros), len(all_enums),
         len(all_globals), n_fields, n_docs))

    if resmap:
        w("## Objects (%d)\n" % len(resmap["objects"]))
        w("Object | Parent | Sprite | Events")
        w("--- | --- | --- | ---")
        for o in sorted(resmap["objects"], key=lambda x: x["name"].lower()):
            evs = ", ".join(e["label"] for e in o["events"]) or "—"
            w("`%s` | %s | %s | %s" % (
                o["name"], o["parent"] or "—", o["sprite"] or "—", evs))
        w("")
        w("## Scripts (%d)\n" % len(resmap["scripts"]))
    else:
        w("## Scripts\n")

    w("Script file | Functions / constructors defined")
    w("--- | ---")
    for rel in sorted(funcs_by_file):
        fs = sorted(funcs_by_file[rel], key=lambda s: s["line"])
        names = ", ".join(
            ("%s*" % s["name"]) if s["kind"] == "constructor" else s["name"]
            for s in fs)
        w("`%s` | %s" % (rel, names))
    w("\n(* = constructor)\n")

    if all_enums:
        w("## Enums (%d)\n" % len(all_enums))
        for name, rel, line in sorted(all_enums):
            parts = []
            for m in sorted(enum_members.get(name, []), key=lambda x: x["line"]):
                parts.append("%s=%s" % (m["name"], m["value"]) if m.get("value")
                             else m["name"])
            body = (" — " + ", ".join(parts)) if parts else ""
            w("- `%s` (%s:%d)%s" % (name, rel, line, body))
        w("")
    if all_macros:
        w("## Macros (%d)\n" % len(all_macros))
        for name, rel, line in sorted(all_macros):
            w("- `%s` — %s:%d" % (name, rel, line))
        w("")

    (root / PROJECT_INDEX_FILE).write_text("\n".join(out) + "\n", encoding="utf-8")
    return len(out)


def emit(root, dialect):
    index = load_index(root)
    dialect = index.get("dialect", dialect)
    ntags = emit_tags(root, index)
    emit_project_index(root, index, dialect)
    print("emitted tags (%d symbols) + %s" % (ntags, PROJECT_INDEX_FILE))


# --------------------------------------------------------------------------- #
#  CLI                                                                          #
# --------------------------------------------------------------------------- #

def detect_dialect(root):
    """Choose a dialect from the project's .yyp IDEVersion. `$"..."` template
    strings (which the 2026 parser handles) exist from GameMaker 2023.8+, so
    anything newer than the 2022 LTS line maps to 2026; otherwise 2022."""
    for yyp in Path(root).glob("*.yyp"):
        try:
            ide = _load_gm_json(yyp).get("MetaData", {}).get("IDEVersion", "")
        except Exception:
            continue
        bits = ide.split(".")
        try:
            ver = (int(bits[0]), int(bits[1]) if len(bits) > 1 else 0)
        except (ValueError, IndexError):
            continue
        return "2026" if ver >= (2023, 8) else "2022"
    return "2022"


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="GML project indexer (tags + PROJECT_INDEX.md, incremental)")
    ap.add_argument("--root", default=".", help="project root (default: cwd)")
    ap.add_argument("--dialect", choices=["2022", "2026", "auto"], default="auto",
                    help="GML grammar; 'auto' reads the .yyp IDEVersion")
    ap.add_argument("--rebuild", action="store_true", help="full reparse")
    ap.add_argument("--update", nargs="*", metavar="FILE",
                    help="reparse only these files, then re-emit")
    ap.add_argument("--from-stdin0", action="store_true",
                    help="read NUL-separated file paths from stdin (pairs with "
                         "`git diff -z`); union with any --update args")
    ap.add_argument("--emit", action="store_true",
                    help="regenerate tags + PROJECT_INDEX.md from index.json")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.root)
    dialect = detect_dialect(root) if args.dialect == "auto" else args.dialect
    if args.dialect == "auto":
        print("detected GML dialect: %s" % dialect, file=sys.stderr)

    if args.rebuild:
        rebuild(root, dialect)
        emit(root, dialect)
    elif args.update is not None or args.from_stdin0:
        files = list(args.update or [])
        if args.from_stdin0:
            data = sys.stdin.buffer.read()
            files += [p.decode("utf-8", "replace") for p in data.split(b"\x00") if p]
        update(root, files, dialect)
        emit(root, dialect)
    elif args.emit:
        emit(root, dialect)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
