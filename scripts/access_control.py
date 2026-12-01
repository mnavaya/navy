"""Role-based access control for Morut ops/finance tools (synthetic data project).

Usage:
    from scripts.access_control import authenticate, can, require
    user = authenticate("ops_demo", pw)         # -> dict or None
    require(user, "beds.approve_high_risk")     # raises PermissionError
"""
from __future__ import annotations
import hashlib, hmac, json, os, secrets
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
try:
    from modules.envconfig import env as _env
except Exception:
    def _env(k, default=None):
        return os.environ.get("MORUT_" + k) or os.environ.get("RGH_" + k) or default
USERS_FILE = Path(_env("USERS_FILE") or (ROOT / "users.json"))
ITERATIONS = 600_000
ROLES = ("admin", "cfo", "ops_manager", "analyst")

# permission -> roles. Keep in sync with docs/PERMISSIONS.md
PERMISSIONS = {
    "finance.read":               {"cfo", "analyst"},
    "finance.cfo_brief":          {"cfo", "analyst"},
    "ops.summary.read":           {"cfo", "ops_manager", "analyst"},
    "ops.detail.read":            {"ops_manager", "analyst"},
    "beds.read":                  {"ops_manager", "analyst"},
    "beds.allocate":              {"ops_manager"},
    "beds.approve_high_risk":     {"ops_manager"},
    "staffing.read":              {"ops_manager", "analyst"},
    "staffing.edit":              {"ops_manager"},
    "market_intel.read.all":      {"cfo", "analyst"},
    "market_intel.read.demand":   {"cfo", "ops_manager", "analyst"},
    "market_intel.read.regulatory": {"cfo", "ops_manager", "analyst"},
    "market_intel.run":           {"cfo", "admin"},
    "users.manage":               {"admin"},
}
MARKET_AREA_PERM = {"competitor": "market_intel.read.all", "payer": "market_intel.read.all",
                    "supply": "market_intel.read.all", "demand": "market_intel.read.demand",
                    "regulatory": "market_intel.read.regulatory"}


def hash_password(pw: str, salt: bytes | None = None) -> dict:
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, ITERATIONS)
    return {"algo": "pbkdf2_sha256", "iterations": ITERATIONS, "salt": salt.hex(), "hash": dk.hex()}


def verify_password(pw: str, rec: dict) -> bool:
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(rec["salt"]), rec["iterations"])
    return hmac.compare_digest(dk.hex(), rec["hash"])


def load_users() -> dict:
    return json.loads(USERS_FILE.read_text()) if USERS_FILE.exists() else {}


def save_users(users: dict) -> None:
    tmp = USERS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(users, indent=2))
    os.chmod(tmp, 0o600); tmp.replace(USERS_FILE)


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def authenticate(username: str, pw: str) -> dict | None:
    u = load_users().get(username)
    if not u or u.get("disabled"):
        hash_password(pw)  # constant-ish timing
        return None
    if not verify_password(pw, u["password"]):
        return None
    return {"username": username, "role": u["role"]}


def can(user: dict | None, perm: str) -> bool:
    return bool(user) and user["role"] in PERMISSIONS.get(perm, set())


def require(user: dict | None, perm: str) -> None:
    if not can(user, perm):
        raise PermissionError(f"{(user or {}).get('username','anonymous')} lacks {perm}")


def can_read_market_area(user, area: str) -> bool:
    return can(user, MARKET_AREA_PERM.get(area, "market_intel.read.all"))
