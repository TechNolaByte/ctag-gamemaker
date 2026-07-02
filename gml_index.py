#!/usr/bin/env python3
"""CLI entry point for the GML indexer.

Works as a repo script AND when vendored into a project's `.claude-index/`
(the sibling `gmlindex/` package travels alongside it). All logic lives in the
package; this file just puts the package on sys.path and dispatches.

  python gml_index.py --root <project> --rebuild        full index
  python gml_index.py --root <project> --update <files>  incremental
  python gml_index.py --root <project> --emit            re-emit artifacts
  python gml_index.py --dialect {2022,2026,auto}         grammar (default auto)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gmlindex.core import main

if __name__ == "__main__":
    main()
