"""High-risk allocation approvals log. Never auto-commits to beds/allocations CSVs."""
from __future__ import annotations
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .paths import APPROVALS_LOG, DATA_DIR, DECISIONS_FILE


def _ensure() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not APPROVALS_LOG.exists():
        APPROVALS_LOG.touch()
        os.chmod(APPROVALS_LOG, 0o600)
    if not DECISIONS_FILE.exists():
        DECISIONS_FILE.write_text("{}")
        os.chmod(DECISIONS_FILE, 0o600)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_decisions() -> dict[str, Any]:
    _ensure()
    try:
        return json.loads(DECISIONS_FILE.read_text() or "{}")
    except json.JSONDecodeError:
        return {}


def save_decisions(d: dict[str, Any]) -> None:
    _ensure()
    tmp = DECISIONS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=2))
    os.chmod(tmp, 0o600)
    tmp.replace(DECISIONS_FILE)


def append_log(entry: dict[str, Any]) -> None:
    _ensure()
    with APPROVALS_LOG.open("a") as f:
        f.write(json.dumps(entry) + "\n")


def record_decision(
    *,
    allocation_id: str,
    encounter_id: str,
    proposed_bed_id: str,
    action: str,
    username: str,
    role: str,
    note: str = "",
) -> dict[str, Any]:
    """action in {'approved','overridden'}. Logs only; does not mutate allocations.csv."""
    if action not in ("approved", "overridden"):
        raise ValueError("action must be approved or overridden")
    entry = {
        "ts": now_iso(),
        "allocation_id": allocation_id,
        "encounter_id": encounter_id,
        "proposed_bed_id": proposed_bed_id,
        "action": action,
        "approver": username,
        "approver_role": role,
        "note": note,
        "committed": False,
        "note_system": "decision-support only; not committed to bed board",
    }
    append_log(entry)
    decisions = load_decisions()
    decisions[allocation_id] = entry
    save_decisions(decisions)
    return entry


def recent_log(limit: int = 50) -> list[dict[str, Any]]:
    _ensure()
    lines = APPROVALS_LOG.read_text().strip().splitlines()
    out = []
    for line in lines[-limit:]:
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return list(reversed(out))
