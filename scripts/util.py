
from __future__ import annotations
import hashlib
from datetime import datetime, timedelta
from config import SEED, rng

def ts(dt):
    if dt is None:
        return ""
    return dt.isoformat()

def hid(prefix, *parts):
    raw = "|".join(str(p) for p in parts)
    h = hashlib.sha256(f"{SEED}|{raw}".encode()).hexdigest()[:6].upper()
    return f"{prefix}-{h}"

def choice(seq, p=None):
    seq = list(seq)
    if p is None:
        return seq[int(rng.integers(0, len(seq)))]
    p = __import__("numpy").array(p, dtype=float)
    p = p / p.sum()
    return seq[int(rng.choice(len(seq), p=p))]

def randint(a, b):
    return int(rng.integers(a, b + 1))

def clip_age(age: int) -> int:
    return 90 if age >= 90 else max(0, int(age))

def iso_covers(bed_iso: str, required: str) -> bool:
    rank = {"none": 0, "contact": 1, "droplet": 2, "airborne": 3, "negative_pressure": 4}
    return rank.get(bed_iso or "none", 0) >= rank.get(required or "none", 0)

def parse_ts(s):
    if not s:
        return None
    return datetime.fromisoformat(s)

def weekday(dt: datetime) -> bool:
    return dt.weekday() < 5

def write_csv(path, rows, fieldnames):
    import csv
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") if r.get(k, "") is not None else "" for k in fieldnames})

def audit_hash(payload: dict) -> str:
    import json
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()[:16]
