#!/usr/bin/env python3
"""Idempotent seed of procurement demo users + init procurement DB.
Appends passwords to .secrets/demo_passwords.txt (never prints them).
Does not remove existing users/roles.
"""
from __future__ import annotations
import os, secrets, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scripts.access_control import hash_password, load_users, save_users, now, ROOT
from modules import procurement

SECRETS = ROOT / ".secrets" / "demo_passwords.txt"

# username, role, department, display_name
DEMO = [
    ("chef_demo", "requester", "kitchen", "Demo Chef (Kitchen)"),
    ("kitchen_head_demo", "dept_head", "kitchen", "Demo Kitchen Dept Head"),
    ("pharm_req_demo", "requester", "pharmacy", "Demo Pharmacy Requester"),
    ("pharm_head_demo", "dept_head", "pharmacy", "Demo Pharmacy Dept Head"),
    ("finance_demo", "finance_approver", None, "Demo Finance Approver"),
]


def gen_pw() -> str:
    return secrets.token_urlsafe(18)


def main():
    procurement.init_db(reset=False)
    users = load_users()
    SECRETS.parent.mkdir(mode=0o700, exist_ok=True)
    existing_lines = SECRETS.read_text().splitlines() if SECRETS.exists() else [
        "# DEMO accounts only (no real people). Local secret — do not commit."
    ]
    known = {ln.split("\t")[0] for ln in existing_lines if ln and not ln.startswith("#") and "\t" in ln}
    added = []
    for name, role, dept, display in DEMO:
        if name in users:
            # ensure department field present
            users[name].setdefault("department", dept)
            users[name].setdefault("display_name", display)
            continue
        pw = gen_pw()
        users[name] = {
            "role": role, "password": hash_password(pw), "disabled": False,
            "created": now(), "demo": True, "department": dept, "display_name": display,
        }
        if name not in known:
            existing_lines.append(f"{name}\t{role}\t{pw}")
        added.append(name)
    save_users(users)
    fd = os.open(SECRETS, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write("\n".join(existing_lines).rstrip() + "\n")
    os.chmod(SECRETS, 0o600)
    print(f"procurement DB ready; users ensured={len(DEMO)}; newly_created={len(added)}")
    # do not print passwords


if __name__ == "__main__":
    main()
