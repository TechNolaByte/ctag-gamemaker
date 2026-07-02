#!/usr/bin/env python3
"""Driver: python run_parser.py <file.gml|-> [dialect=2022] -> JSON symbols.
Use "-" to read GML from stdin. For Create-event instance fields, import
gmlindex.core.instance_fields(text, dialect, owner) directly."""
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gmlindex

path = sys.argv[1]
dialect = sys.argv[2] if len(sys.argv) > 2 else "2022"
text = sys.stdin.read() if path == "-" else \
    Path(path).read_text(encoding="utf-8-sig", errors="replace")
try:
    print(json.dumps(gmlindex.get_parser(dialect)(text), indent=1))
except Exception as e:
    import traceback
    print("CRASH: %s" % e)
    traceback.print_exc()
    sys.exit(2)
