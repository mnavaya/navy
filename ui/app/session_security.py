"""Session versioning, login lockout/rate-limit, CSRF, TOTP MFA helpers."""
from __future__ import annotations
import os
import secrets
import time
from collections import defaultdict
from threading import Lock

from modules.account_security import (  # noqa: F401
    MFA_REQUIRED_ROLES, bump_session_version, confirm_totp, disable_totp,
    enroll_totp, ensure_session_version, user_has_totp, verify_totp,
)
from scripts.access_control import load_users
from modules.envconfig import env, env_bool, env_int

LOCKOUT_THRESHOLD = env_int("LOGIN_LOCKOUT_THRESHOLD", 5)
LOCKOUT_SECONDS = env_int("LOGIN_LOCKOUT_SECONDS", 900)
RATE_WINDOW = 60.0
RATE_MAX = env_int("LOGIN_RATE_MAX", 20)

_lock = Lock()
_failures: dict[str, list[float]] = defaultdict(list)
_lockouts: dict[str, float] = {}
_ip_hits: dict[str, list[float]] = defaultdict(list)


def require_mfa_env() -> bool:
    return env_bool("REQUIRE_MFA", False)


def mfa_required_for_role(role: str) -> bool:
    return require_mfa_env() and role in MFA_REQUIRED_ROLES


def resolve_session_user(session_user: dict | None) -> dict | None:
    if not session_user or "username" not in session_user:
        return None
    username = session_user["username"]
    rec = load_users().get(username)
    if not rec or rec.get("disabled"):
        return None
    if rec.get("role") != session_user.get("role"):
        return None
    stored_ver = int(rec.get("session_version") or 0)
    sess_ver = int(session_user.get("session_version") or 0)
    if stored_ver != sess_ver:
        return None
    return {
        "username": username,
        "role": rec["role"],
        "department": rec.get("department"),
        "display_name": rec.get("display_name"),
        "session_version": stored_ver,
        "totp_enabled": bool(rec.get("totp_enabled")),
    }


def session_payload(user: dict) -> dict:
    ver = ensure_session_version(user["username"])
    return {
        "username": user["username"],
        "role": user["role"],
        "department": user.get("department"),
        "display_name": user.get("display_name"),
        "session_version": ver,
        "totp_enabled": user_has_totp(user["username"]),
    }


def _prune(ts_list: list[float], window: float, now: float) -> list[float]:
    return [t for t in ts_list if now - t < window]


def check_rate_limit(ip: str) -> bool:
    now = time.time()
    with _lock:
        hits = _prune(_ip_hits[ip], RATE_WINDOW, now)
        if len(hits) >= RATE_MAX:
            _ip_hits[ip] = hits
            return False
        hits.append(now)
        _ip_hits[ip] = hits
        return True


def is_locked(username: str, ip: str) -> bool:
    """Account lockout is per-username (IP abuse handled by rate limit)."""
    now = time.time()
    key = f"u:{username.lower()}"
    with _lock:
        until = _lockouts.get(key, 0)
        if until > now:
            return True
        if until and until <= now:
            _lockouts.pop(key, None)
        return False


def record_failure(username: str, ip: str) -> None:
    now = time.time()
    key = f"u:{username.lower()}"
    with _lock:
        fails = _prune(_failures[key], LOCKOUT_SECONDS, now)
        fails.append(now)
        _failures[key] = fails
        if len(fails) >= LOCKOUT_THRESHOLD:
            _lockouts[key] = now + LOCKOUT_SECONDS
            _failures[key] = []


def clear_failures(username: str, ip: str) -> None:
    with _lock:
        _failures.pop(f"u:{username.lower()}", None)
        _lockouts.pop(f"u:{username.lower()}", None)


def ensure_csrf(session: dict) -> str:
    tok = session.get("csrf_token")
    if not tok:
        tok = secrets.token_urlsafe(32)
        session["csrf_token"] = tok
    return tok


def validate_csrf(session: dict, token: str | None) -> bool:
    expected = session.get("csrf_token")
    if not expected or not token:
        return False
    return secrets.compare_digest(str(expected), str(token))
