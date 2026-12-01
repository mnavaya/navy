"""Shared paths for the RGH UI (does not import or edit scripts/config.py)."""
from __future__ import annotations
from pathlib import Path

UI_ROOT = Path(__file__).resolve().parent.parent
ROOT = UI_ROOT.parent
DATA_DIR = UI_ROOT / "data"
APPROVALS_LOG = DATA_DIR / "approvals_log.jsonl"
DECISIONS_FILE = DATA_DIR / "allocation_decisions.json"
CHARTS = ROOT / "charts"
FINANCE = ROOT / "finance"
FINANCE_CHARTS = FINANCE / "charts"
MARKET = ROOT / "market_intel"
PREDICTIVE = ROOT / "predictive"
PREDICTIVE_OUT = PREDICTIVE / "output"
ASSISTANT = ROOT / "assistant"
ASK_PY = ASSISTANT / "ask.py"
USERS_FILE = ROOT / "users.json"
