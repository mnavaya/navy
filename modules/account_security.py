"""Account security helpers shared by UI and scripts/users.py (session version, TOTP)."""
from __future__ import annotations
import pyotp
from scripts.access_control import load_users, save_users, now as ac_now

MFA_REQUIRED_ROLES = {"admin", "cfo", "finance_approver", "security"}


def bump_session_version(username: str) -> int:
    users = load_users()
    u = users.get(username)
    if not u:
        return 0
    ver = int(u.get("session_version") or 0) + 1
    u["session_version"] = ver
    save_users(users)
    return ver


def ensure_session_version(username: str) -> int:
    users = load_users()
    u = users.get(username)
    if not u:
        return 0
    if "session_version" not in u:
        u["session_version"] = 0
        save_users(users)
    return int(u.get("session_version") or 0)


def user_has_totp(username: str) -> bool:
    u = load_users().get(username) or {}
    return bool(u.get("totp_secret") and u.get("totp_enabled"))


def enroll_totp(username: str) -> dict:
    users = load_users()
    u = users[username]
    secret = pyotp.random_base32()
    u["totp_secret"] = secret
    u["totp_enabled"] = False
    u["totp_enrolled_at"] = ac_now()
    save_users(users)
    totp = pyotp.TOTP(secret)
    uri = totp.provisioning_uri(name=username, issuer_name="Morut Ops Console")
    return {"secret": secret, "uri": uri}


def confirm_totp(username: str, code: str) -> bool:
    users = load_users()
    u = users.get(username) or {}
    secret = u.get("totp_secret")
    if not secret:
        return False
    if not pyotp.TOTP(secret).verify(code.strip(), valid_window=1):
        return False
    u["totp_enabled"] = True
    save_users(users)
    return True


def verify_totp(username: str, code: str) -> bool:
    u = load_users().get(username) or {}
    secret = u.get("totp_secret")
    if not secret or not u.get("totp_enabled"):
        return False
    return pyotp.TOTP(secret).verify((code or "").strip(), valid_window=1)


def disable_totp(username: str) -> None:
    users = load_users()
    u = users.get(username)
    if not u:
        return
    u.pop("totp_secret", None)
    u["totp_enabled"] = False
    save_users(users)
    bump_session_version(username)
