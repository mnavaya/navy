#!/usr/bin/env python3
"""User admin CLI. Mutating commands require admin credentials (--as admin, password prompted
or MORUT_ADMIN_PASSWORD / RGH_ADMIN_PASSWORD env) except `seed-demo` which only runs when users.json is empty.

  python3 scripts/users.py seed-demo
  python3 scripts/users.py --as admin create <user> <role> [--department kitchen] [--generate]
  python3 scripts/users.py --as admin set-department <user> <department|none>
  python3 scripts/users.py --as admin set-role <user> <role>
  python3 scripts/users.py --as admin list
  python3 scripts/users.py --as admin disable|enable <user>
  python3 scripts/users.py --as admin reset <user> [--generate]
  python3 scripts/users.py --as admin enroll-mfa <user>   # prints provisioning URI once
  python3 scripts/users.py --as admin confirm-mfa <user> <code>
  python3 scripts/users.py --as admin disable-mfa <user>
  python3 scripts/users.py login <user>
  python3 scripts/users.py check <user> <permission>
"""
from __future__ import annotations
import argparse, getpass, os, secrets, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scripts.access_control import (ROOT, authenticate, can, hash_password,
                                    load_users, now, save_users)
from modules.permissions_ext import all_roles, all_permissions, EXT_ROLES
from modules import audit
from modules.permissions_ext import authenticate_ext  # noqa: F401

# Prefer extended role set; fall back to base if import path odd
try:
    ROLES = all_roles()
except Exception:
    from scripts.access_control import ROLES as ROLES  # type: ignore

SECRETS = ROOT / ".secrets" / "demo_passwords.txt"
DEMO = [("admin", "admin"), ("cfo_demo", "cfo"), ("ops_demo", "ops_manager"), ("analyst_demo", "analyst")]
MIN_PW = 15


def gen_pw() -> str:
    return secrets.token_urlsafe(18)


def admin_session(name):
    pw = (os.environ.get("MORUT_ADMIN_PASSWORD") or os.environ.get("RGH_ADMIN_PASSWORD")) or getpass.getpass(f"password for {name}: ")
    u = authenticate(name, pw)
    if not can(u, "users.manage"):
        sys.exit("denied: admin authentication failed")
    return u


def _bump(username: str) -> None:
    users = load_users()
    if username in users:
        users[username]["session_version"] = int(users[username].get("session_version") or 0) + 1
        save_users(users)


def _audit(actor, action, resource, detail=None):
    try:
        audit.log_event(actor, action, resource, "success", detail=detail or {})
    except Exception as e:
        print(f"warning: audit log failed: {e}", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--as", dest="actor")
    ap.add_argument("cmd"); ap.add_argument("args", nargs="*")
    ap.add_argument("--generate", action="store_true")
    ap.add_argument("--department", default=None, help="department id for requester/dept_head")
    a = ap.parse_args()
    users = load_users()

    if a.cmd == "seed-demo":
        if users: sys.exit("users.json not empty; refusing to reseed")
        SECRETS.parent.mkdir(mode=0o700, exist_ok=True)
        lines = ["# DEMO accounts only (no real people). Local secret — do not commit."]
        for name, role in DEMO:
            pw = gen_pw()
            users[name] = {"role": role, "password": hash_password(pw), "disabled": False,
                           "created": now(), "demo": True, "session_version": 0}
            lines.append(f"{name}\t{role}\t{pw}")
        save_users(users)
        fd = os.open(SECRETS, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f: f.write("\n".join(lines) + "\n")
        os.chmod(SECRETS, 0o600)
        print(f"seeded {len(DEMO)} demo users; passwords in {SECRETS}"); return
    if a.cmd == "login":
        u = authenticate(a.args[0], getpass.getpass("password: ") if sys.stdin.isatty() else sys.stdin.readline().rstrip("\n"))
        print(f"OK role={u['role']}" if u else "FAILED"); sys.exit(0 if u else 1)
    if a.cmd == "check":
        u = users.get(a.args[0])
        perms = all_permissions()
        ok = bool(u) and not u.get("disabled") and u["role"] in perms.get(a.args[1], set())
        print("ALLOW" if ok else "DENY"); sys.exit(0 if ok else 1)
    if a.cmd == "roles":
        print(" ".join(ROLES)); return

    if not a.actor: sys.exit("--as <admin user> required")
    actor = admin_session(a.actor)
    users = load_users()

    if a.cmd == "list":
        for n, u in sorted(users.items()):
            dept = u.get("department") or "-"
            mfa = "mfa" if u.get("totp_enabled") else "-"
            print(f"{n:20} {u['role']:16} dept={dept:12} {('DISABLED' if u.get('disabled') else 'active'):9} "
                  f"sv={u.get('session_version',0)} {mfa:3} {u.get('created','')}")
    elif a.cmd == "create":
        if len(a.args) < 2: sys.exit("usage: create <user> <role>")
        name, role = a.args[0], a.args[1]
        if role not in ROLES: sys.exit(f"role must be one of {ROLES}")
        if name in users: sys.exit("exists")
        pw = gen_pw() if a.generate else getpass.getpass("new password: ")
        if len(pw) < MIN_PW: sys.exit(f"password must be >= {MIN_PW} chars")
        dept = a.department
        if role in ("requester", "dept_head") and not dept:
            sys.exit("--department required for requester/dept_head")
        users[name] = {"role": role, "password": hash_password(pw), "disabled": False,
                       "created": now(), "session_version": 0}
        if dept and dept.lower() != "none":
            users[name]["department"] = dept
        save_users(users)
        _audit(actor, "users.create", f"user:{name}", {"role": role, "department": dept})
        print(f"created {name} ({role})" + (f" dept={dept}" if dept else ""))
        if a.generate: print(f"generated password: {pw}  (shown once)")
    elif a.cmd == "set-role":
        name, role = a.args[0], a.args[1]
        if role not in ROLES: sys.exit(f"role must be one of {ROLES}")
        if name not in users: sys.exit("unknown user")
        old = users[name]["role"]
        users[name]["role"] = role
        users[name]["session_version"] = int(users[name].get("session_version") or 0) + 1
        save_users(users)
        _audit(actor, "users.set_role", f"user:{name}", {"from": old, "to": role})
        print(f"role {name}: {old} -> {role} (sessions invalidated)")
    elif a.cmd == "set-department":
        name, dept = a.args[0], a.args[1]
        if name not in users: sys.exit("unknown user")
        if dept.lower() == "none":
            users[name].pop("department", None); dept = None
        else:
            users[name]["department"] = dept
        users[name]["session_version"] = int(users[name].get("session_version") or 0) + 1
        save_users(users)
        _audit(actor, "users.set_department", f"user:{name}", {"department": dept})
        print(f"department {name} -> {dept} (sessions invalidated)")
    elif a.cmd in ("disable", "enable"):
        if a.args[0] not in users: sys.exit("unknown user")
        users[a.args[0]]["disabled"] = a.cmd == "disable"
        users[a.args[0]]["session_version"] = int(users[a.args[0]].get("session_version") or 0) + 1
        save_users(users)
        _audit(actor, f"users.{a.cmd}", f"user:{a.args[0]}")
        print(f"{a.cmd}d {a.args[0]} (sessions invalidated)")
    elif a.cmd == "reset":
        if a.args[0] not in users: sys.exit("unknown user")
        pw = gen_pw() if a.generate else getpass.getpass("new password: ")
        if len(pw) < MIN_PW: sys.exit(f"password must be >= {MIN_PW} chars")
        users[a.args[0]]["password"] = hash_password(pw)
        users[a.args[0]]["pw_reset"] = now()
        users[a.args[0]]["session_version"] = int(users[a.args[0]].get("session_version") or 0) + 1
        save_users(users)
        _audit(actor, "users.reset_password", f"user:{a.args[0]}")
        print(f"reset {a.args[0]} (sessions invalidated)")
        if a.generate: print(f"generated password: {pw}  (shown once)")
    elif a.cmd == "enroll-mfa":
        from modules.account_security import enroll_totp
        name = a.args[0]
        if name not in users: sys.exit("unknown user")
        info = enroll_totp(name)
        _audit(actor, "users.enroll_mfa", f"user:{name}")
        print(f"TOTP secret for {name}: {info['secret']}")
        print(f"Provisioning URI:\n{info['uri']}")
        print("User must confirm with: --as admin confirm-mfa <user> <code>")
    elif a.cmd == "confirm-mfa":
        from modules.account_security import confirm_totp
        name, code = a.args[0], a.args[1]
        if not confirm_totp(name, code):
            sys.exit("invalid code")
        _audit(actor, "users.confirm_mfa", f"user:{name}")
        print(f"MFA enabled for {name}")
    elif a.cmd == "disable-mfa":
        from modules.account_security import disable_totp
        disable_totp(a.args[0])
        _audit(actor, "users.disable_mfa", f"user:{a.args[0]}")
        print(f"MFA disabled for {a.args[0]}")
    else:
        sys.exit("unknown command")


if __name__ == "__main__":
    main()
