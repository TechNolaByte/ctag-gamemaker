#!/bin/bash
# Vendor gml-claude-index into a GameMaker project, install the pre-commit hook,
# and build the initial index. Portable (run via Git Bash on Windows).
#
#   scripts/install.sh <path-to-gml-project-dir>   # the dir that holds the .yyp
set -euo pipefail

TOOL_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PROJECT="${1:?usage: install.sh <path-to-gml-project-dir> (the dir holding the .yyp)}"
PROJECT="$(cd "$PROJECT" && pwd)"
PY="$(command -v python || command -v python3)"

ls "$PROJECT"/*.yyp >/dev/null 2>&1 || \
  echo "warning: no .yyp found in $PROJECT -- is this a GameMaker project dir?" >&2

REPO="$(git -C "$PROJECT" rev-parse --show-toplevel)"
SUBDIR="$("$PY" - "$REPO" "$PROJECT" <<'PY'
import os, sys
rel = os.path.relpath(sys.argv[2], sys.argv[1]).replace("\\", "/")
print("" if rel == "." else rel)
PY
)"

echo "tool:    $TOOL_ROOT"
echo "project: $PROJECT"
echo "repo:    $REPO"
echo "subdir:  ${SUBDIR:-<repo root>}"

# 1. vendor the package + CLI entry
DEST="$PROJECT/.claude-index"
mkdir -p "$DEST/gmlindex"
cp "$TOOL_ROOT"/gmlindex/*.py "$DEST/gmlindex/"
cp "$TOOL_ROOT"/gml_index.py "$DEST/gml_index.py"
printf '__pycache__/\n*.pyc\n' > "$DEST/.gitignore"    # don't version bytecode caches

# 2. install the pre-commit hook with PROJECT_SUBDIR substituted
HOOK="$REPO/.git/hooks/pre-commit"
sed "s#__PROJECT_SUBDIR__#${SUBDIR}#" "$TOOL_ROOT/hooks/pre-commit.template" > "$HOOK"
chmod +x "$HOOK"

# 3. seed a CLAUDE.md if the project has none
[ -f "$PROJECT/CLAUDE.md" ] || cp "$TOOL_ROOT/templates/CLAUDE.md" "$PROJECT/CLAUDE.md"

# 4. build the initial index (dialect auto-detected from the .yyp)
"$PY" "$DEST/gml_index.py" --root "$PROJECT" --rebuild

echo
echo "installed. review $PROJECT/PROJECT_INDEX.md and $PROJECT/tags, then commit."
echo "the pre-commit hook now keeps the index fresh on each commit."
