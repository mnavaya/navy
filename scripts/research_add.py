#!/usr/bin/env python3
"""CLI for the Morut Research watchlist.

Usage (from the repo root, JSON on stdout):

  PYTHONPATH=$PWD python3 scripts/research_add.py add --title "..." --source-url "..." \\
      --summary "..." --tags "tag-one, tag-two" --relevance "..." --evidence "news" \\
      [--seen-via "LinkedIn post"] [--idea-id IDEA-0007] [--example]

  PYTHONPATH=$PWD python3 scripts/research_add.py list --since 2026-12-01
  PYTHONPATH=$PWD python3 scripts/research_add.py exists --title "..." --source-url "..."

Equivalent: python3 -m modules.research add|list|exists ...

Creates and seeds modules/data/research.sqlite if it is missing. Duplicates (same
normalized URL or title) are skipped. The actor on the journal and shared audit
log is research-bot. Synthetic / de-identified planning data only; never diagnoses.
"""
from __future__ import annotations
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from modules.research import cli_main  # noqa: E402


if __name__ == '__main__':
    raise SystemExit(cli_main())
