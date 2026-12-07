"""Append-only, hash-chained audit log (JSONL). Each record stores prev_hash and hash=SHA256(canonical record without hash)."""
from __future__ import annotations
import hashlib, json, os
from contextlib import contextmanager
try:  # POSIX
    import fcntl
except ImportError:  # Windows
    fcntl = None
    import msvcrt, time
from datetime import datetime, timezone
from pathlib import Path
from .envconfig import env
DEFAULT_LOG = Path(env("AUDIT_LOG") or (Path(__file__).resolve().parent / "data" / "audit_log.jsonl"))
GENESIS = "0" * 64

def _h(rec: dict) -> str:
    return hashlib.sha256(json.dumps(rec, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

def _last(path: Path):
    if not path.exists() or path.stat().st_size == 0: return 0, GENESIS
    line = path.read_text(encoding="utf-8").rstrip("\n").split("\n")[-1]; r = json.loads(line); return r["seq"], r["hash"]

@contextmanager
def _locked(path: Path):
    """Exclusive cross-process lock: flock on POSIX, msvcrt byte lock on a sidecar .lock file on Windows."""
    if fcntl is not None:
        with open(path, "a+") as lf:
            fcntl.flock(lf, fcntl.LOCK_EX)
            try: yield
            finally: fcntl.flock(lf, fcntl.LOCK_UN)
        return
    lp = path.with_name(path.name + ".lock")
    with open(lp, "a+b") as lf:
        lf.seek(0)
        while True:
            try: msvcrt.locking(lf.fileno(), msvcrt.LK_NBLCK, 1); break
            except OSError: time.sleep(0.05)
        try: yield
        finally:
            lf.seek(0); msvcrt.locking(lf.fileno(), msvcrt.LK_UNLCK, 1)

def log_event(user, action: str, resource: str, outcome: str = "success", detail: dict | None = None, path: Path | str | None = None) -> dict:
    path = Path(path or DEFAULT_LOG); path.parent.mkdir(parents=True, exist_ok=True)
    uname = user.get("username") if isinstance(user, dict) else str(user); role = user.get("role") if isinstance(user, dict) else None
    with _locked(path), open(path, "a+", encoding="utf-8") as f:
        seq, prev = _last(path)
        rec = {"seq": seq + 1, "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), "user": uname, "role": role,
               "action": action, "resource": resource, "outcome": outcome, "detail": detail or {}, "prev_hash": prev}
        rec["hash"] = _h(rec); f.write(json.dumps(rec, sort_keys=True) + "\n"); f.flush(); os.fsync(f.fileno())
    try: os.chmod(path, 0o600)
    except OSError: pass
    return rec

def verify(path: Path | str | None = None) -> dict:
    path = Path(path or DEFAULT_LOG); prev = GENESIS; n = 0
    if not path.exists(): return {"ok": True, "records": 0, "first_bad_seq": None, "error": None}
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        try: r = json.loads(line)
        except json.JSONDecodeError: return {"ok": False, "records": n, "first_bad_seq": i, "error": "unparseable line"}
        h = r.pop("hash", None)
        if r.get("seq") != i: return {"ok": False, "records": n, "first_bad_seq": i, "error": "sequence gap/reorder"}
        if r.get("prev_hash") != prev: return {"ok": False, "records": n, "first_bad_seq": i, "error": "prev_hash mismatch (deleted/reordered record)"}
        if _h(r) != h: return {"ok": False, "records": n, "first_bad_seq": i, "error": "hash mismatch (record modified)"}
        prev = h; n += 1
    return {"ok": True, "records": n, "first_bad_seq": None, "error": None, "head_hash": prev}

def read_events(path=None, user=None, action=None, limit=500):
    import pandas as pd
    path = Path(path or DEFAULT_LOG)
    if not path.exists(): return pd.DataFrame()
    df = pd.DataFrame([json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()])
    if user: df = df[df.user == user]
    if action: df = df[df.action == action]
    return df.tail(limit)

def guarded(user, perm: str, resource: str, path=None) -> None:
    """require() + audit both allow and deny. Use from UI before serving a module result."""
    from .permissions_ext import can
    ok = can(user, perm); log_event(user, f"access:{perm}", resource, "success" if ok else "denied", path=path)
    if not ok: raise PermissionError(f"{(user or {}).get('username','anonymous')} lacks {perm}")
