"""Badge Access — physical places, badge registry, tap events, badge login (SYNTHETIC).

Physical ACL for doors/areas + alternate console login via badge UID.
Storage: SQLite at modules/data/badge_access.sqlite
Panic/security module stays separate; optional incident stub on high-security deny is off by default.
"""
from __future__ import annotations
import hashlib
import hmac
import json
import secrets
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import audit
from .envconfig import env_bool

DB_PATH = Path(__file__).resolve().parent / "data" / "badge_access.sqlite"

ZONE_LEVELS = ("public", "staff", "restricted", "high-security")
ZONE_MIN_CLEARANCE = {
    "public": 0,
    "staff": 1,
    "restricted": 2,
    "high-security": 3,
}
CLEARANCE_LABELS = {0: "public", 1: "staff", 2: "restricted", 3: "high-security"}
BADGE_STATUSES = ("active", "lost", "revoked")
PIN_REQUIRED_ROLES = {"admin", "cfo", "finance_approver", "security"}
PIN_ITERATIONS = 200_000

# Seed places (synthetic)
SEED_PLACES = [
    {"id": "PLC-LOBBY", "name": "Main Lobby", "zone_level": "public", "min_clearance": 0, "required_roles": []},
    {"id": "PLC-LOAD", "name": "Loading dock", "zone_level": "staff", "min_clearance": 1, "required_roles": []},
    {"id": "PLC-MEDA", "name": "Med room MedSurg A", "zone_level": "staff", "min_clearance": 1, "required_roles": []},
    {"id": "PLC-ICU", "name": "ICU", "zone_level": "restricted", "min_clearance": 2, "required_roles": []},
    {"id": "PLC-NICU", "name": "NICU", "zone_level": "restricted", "min_clearance": 2, "required_roles": []},
    {"id": "PLC-OR", "name": "OR suite", "zone_level": "restricted", "min_clearance": 2, "required_roles": []},
    {"id": "PLC-PHARM", "name": "Pharmacy vault", "zone_level": "high-security", "min_clearance": 3, "required_roles": ["admin", "security", "ops_manager"]},
    {"id": "PLC-CASH", "name": "Cash office", "zone_level": "high-security", "min_clearance": 3, "required_roles": ["admin", "cfo", "finance_approver", "security"]},
    {"id": "PLC-SRV", "name": "Server room", "zone_level": "high-security", "min_clearance": 3, "required_roles": ["admin", "security"]},
    {"id": "PLC-SECC", "name": "Security control room", "zone_level": "high-security", "min_clearance": 3, "required_roles": ["admin", "security"]},
]

# Demo badge UIDs (documented in docs/USERS.md) — mapped after users exist
SEED_BADGES = [
    # badge_id, username, clearance, needs_pin_demo
    ("BADGE-ADMIN-001", "admin", 3, True),
    ("BADGE-CFO-001", "cfo_demo", 2, True),
    ("BADGE-OPS-001", "ops_demo", 2, False),
    ("BADGE-ANALYST-001", "analyst_demo", 1, False),
    ("BADGE-SEC-001", "security_demo", 3, True),
    ("BADGE-CHEF-001", "chef_demo", 1, False),
    ("BADGE-KITCHEN-001", "kitchen_head_demo", 1, False),
    ("BADGE-PHARM-001", "pharm_req_demo", 2, False),
    ("BADGE-PHARMH-001", "pharm_head_demo", 2, False),
    ("BADGE-FIN-001", "finance_demo", 2, True),
]

def _gen_demo_pin() -> str:
    """Random 6-digit demo PIN, generated per badge at seed time; written only to .secrets/ (never committed)."""
    import secrets as _s
    return "".join(_s.choice("0123456789") for _ in range(6))


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso() -> str:
    return _now().isoformat(timespec="seconds")


def _conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(DB_PATH))
    c.row_factory = sqlite3.Row
    return c


def _row(r: sqlite3.Row | None) -> dict | None:
    if r is None:
        return None
    d = dict(r)
    if "required_roles" in d and isinstance(d["required_roles"], str):
        try:
            d["required_roles"] = json.loads(d["required_roles"] or "[]")
        except json.JSONDecodeError:
            d["required_roles"] = []
    return d


def hash_pin(pin: str, salt: bytes | None = None) -> dict:
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, PIN_ITERATIONS)
    return {"algo": "pbkdf2_sha256", "iterations": PIN_ITERATIONS, "salt": salt.hex(), "hash": dk.hex()}


def verify_pin(pin: str, rec: dict | None) -> bool:
    if not rec or not pin:
        return False
    try:
        dk = hashlib.pbkdf2_hmac(
            "sha256", pin.encode(), bytes.fromhex(rec["salt"]), int(rec["iterations"])
        )
        return hmac.compare_digest(dk.hex(), rec["hash"])
    except (KeyError, ValueError, TypeError):
        return False


def allow_badge_login() -> bool:
    # default on in non-prod (caller may pass env); default True when unset
    from .envconfig import env
    v = env("ALLOW_BADGE_LOGIN")
    if v is None:
        return True
    return v.lower() in ("1", "true", "yes", "on")


def init_db(reset: bool = False) -> None:
    with _conn() as c:
        if reset:
            for t in ("badge_events", "badges", "places"):
                c.execute(f"DROP TABLE IF EXISTS {t}")
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS places (
              id TEXT PRIMARY KEY,
              name TEXT NOT NULL,
              zone_level TEXT NOT NULL,
              min_clearance INTEGER NOT NULL DEFAULT 0,
              required_roles TEXT NOT NULL DEFAULT '[]',
              active INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS badges (
              badge_id TEXT PRIMARY KEY,
              username TEXT,
              clearance INTEGER NOT NULL DEFAULT 1,
              status TEXT NOT NULL DEFAULT 'active',
              issued_at TEXT NOT NULL,
              last_seen TEXT,
              pin_salt TEXT,
              pin_hash TEXT,
              pin_iterations INTEGER,
              note TEXT
            );
            CREATE TABLE IF NOT EXISTS badge_events (
              id TEXT PRIMARY KEY,
              ts TEXT NOT NULL,
              badge_id TEXT,
              username TEXT,
              place_id TEXT,
              result TEXT NOT NULL,
              reason TEXT,
              actor TEXT,
              detail TEXT
            );
            """
        )
        if c.execute("SELECT COUNT(*) FROM places").fetchone()[0] == 0:
            for p in SEED_PLACES:
                c.execute(
                    "INSERT INTO places (id, name, zone_level, min_clearance, required_roles, active) VALUES (?,?,?,?,?,1)",
                    (p["id"], p["name"], p["zone_level"], p["min_clearance"],
                     json.dumps(p["required_roles"])),
                )
        c.commit()
    seed_demo_badges()


def seed_demo_badges(force_pins: bool = False) -> list[str]:
    """Ensure demo badges exist for known usernames. Returns newly created badge_ids."""
    init_db_tables_only = False  # noqa — placemarker
    from scripts.access_control import load_users
    users = load_users()
    created: list[str] = []
    secrets_path = Path(__file__).resolve().parent.parent / ".secrets" / "demo_badge_pins.txt"
    pin_lines: list[str] = []
    if secrets_path.exists():
        pin_lines = secrets_path.read_text().splitlines()
    else:
        pin_lines = ["# DEMO badge PINs only (synthetic). Local secret — do not commit."]
    known_pins = {ln.split("\t")[0] for ln in pin_lines if ln and not ln.startswith("#") and "\t" in ln}

    with _conn() as c:
        for badge_id, username, clearance, needs_pin in SEED_BADGES:
            if username not in users:
                continue
            row = c.execute("SELECT badge_id FROM badges WHERE badge_id=?", (badge_id,)).fetchone()
            if row:
                continue
            pin_salt = pin_hash = None
            pin_iter = None
            if needs_pin:
                demo_pin = _gen_demo_pin()
                ph = hash_pin(demo_pin)
                pin_salt, pin_hash, pin_iter = ph["salt"], ph["hash"], ph["iterations"]
                if badge_id not in known_pins:
                    pin_lines.append(f"{badge_id}\t{username}\t{demo_pin}")
                    known_pins.add(badge_id)
            c.execute(
                "INSERT INTO badges (badge_id, username, clearance, status, issued_at, last_seen, pin_salt, pin_hash, pin_iterations, note) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (badge_id, username, clearance, "active", _now_iso(), None,
                 pin_salt, pin_hash, pin_iter, "demo seed"),
            )
            created.append(badge_id)
        c.commit()

    if created or force_pins:
        secrets_path.parent.mkdir(mode=0o700, exist_ok=True)
        import os
        fd = os.open(secrets_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write("\n".join(pin_lines).rstrip() + "\n")
    return created


def list_places(active_only: bool = False) -> list[dict]:
    init_db()
    q = "SELECT * FROM places"
    if active_only:
        q += " WHERE active=1"
    q += " ORDER BY zone_level, name"
    with _conn() as c:
        return [_row(r) for r in c.execute(q)]


def get_place(place_id: str) -> dict:
    init_db()
    with _conn() as c:
        r = c.execute("SELECT * FROM places WHERE id=?", (place_id,)).fetchone()
    if not r:
        raise KeyError(place_id)
    return _row(r)  # type: ignore


def update_place(actor: dict, place_id: str, *, name: str | None = None,
                 zone_level: str | None = None, min_clearance: int | None = None,
                 required_roles: list[str] | None = None, active: bool | None = None) -> dict:
    init_db()
    p = get_place(place_id)
    if name is not None:
        p["name"] = name.strip() or p["name"]
    if zone_level is not None:
        if zone_level not in ZONE_LEVELS:
            raise ValueError("bad zone_level")
        p["zone_level"] = zone_level
        if min_clearance is None:
            p["min_clearance"] = ZONE_MIN_CLEARANCE[zone_level]
    if min_clearance is not None:
        if min_clearance not in CLEARANCE_LABELS:
            raise ValueError("bad min_clearance")
        p["min_clearance"] = int(min_clearance)
    if required_roles is not None:
        p["required_roles"] = list(required_roles)
    if active is not None:
        p["active"] = 1 if active else 0
    with _conn() as c:
        c.execute(
            "UPDATE places SET name=?, zone_level=?, min_clearance=?, required_roles=?, active=? WHERE id=?",
            (p["name"], p["zone_level"], p["min_clearance"], json.dumps(p["required_roles"]),
             int(p["active"]), place_id),
        )
        c.commit()
    audit.log_event(actor, "badges.place.update", f"place:{place_id}", detail={"zone": p["zone_level"], "min_clearance": p["min_clearance"]})
    return get_place(place_id)


def list_badges(status: str | None = None) -> list[dict]:
    init_db()
    with _conn() as c:
        if status:
            rows = c.execute("SELECT * FROM badges WHERE status=? ORDER BY badge_id", (status,)).fetchall()
        else:
            rows = c.execute("SELECT * FROM badges ORDER BY badge_id").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["has_pin"] = bool(d.get("pin_hash"))
        d.pop("pin_salt", None)
        d.pop("pin_hash", None)
        d.pop("pin_iterations", None)
        out.append(d)
    return out


def get_badge(badge_id: str) -> dict | None:
    init_db()
    with _conn() as c:
        r = c.execute("SELECT * FROM badges WHERE badge_id=?", (badge_id.strip().upper(),)).fetchone()
        if not r:
            r = c.execute("SELECT * FROM badges WHERE badge_id=?", (badge_id.strip(),)).fetchone()
    if not r:
        return None
    d = dict(r)
    return d


def issue_badge(actor: dict, badge_id: str, username: str, clearance: int = 1,
                pin: str | None = None, note: str = "") -> dict:
    init_db()
    badge_id = badge_id.strip().upper()
    if not badge_id or len(badge_id) < 4:
        raise ValueError("badge_id too short")
    if clearance not in CLEARANCE_LABELS:
        raise ValueError("bad clearance")
    from scripts.access_control import load_users
    if username not in load_users():
        raise ValueError("unknown username")
    if get_badge(badge_id):
        raise ValueError("badge_id already exists")
    pin_salt = pin_hash = None
    pin_iter = None
    if pin:
        ph = hash_pin(pin)
        pin_salt, pin_hash, pin_iter = ph["salt"], ph["hash"], ph["iterations"]
    with _conn() as c:
        c.execute(
            "INSERT INTO badges (badge_id, username, clearance, status, issued_at, last_seen, pin_salt, pin_hash, pin_iterations, note) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (badge_id, username, clearance, "active", _now_iso(), None, pin_salt, pin_hash, pin_iter, note),
        )
        c.commit()
    audit.log_event(actor, "badges.issue", f"badge:{badge_id}", detail={"username": username, "clearance": clearance})
    return {k: v for k, v in get_badge(badge_id).items() if k not in ("pin_salt", "pin_hash", "pin_iterations")}  # type: ignore


def set_badge_status(actor: dict, badge_id: str, status: str, note: str = "") -> dict:
    init_db()
    if status not in BADGE_STATUSES:
        raise ValueError("bad status")
    b = get_badge(badge_id)
    if not b:
        raise KeyError(badge_id)
    with _conn() as c:
        c.execute("UPDATE badges SET status=?, note=COALESCE(NULLIF(?,''), note) WHERE badge_id=?",
                  (status, note, b["badge_id"]))
        c.commit()
    audit.log_event(actor, f"badges.{status}", f"badge:{b['badge_id']}", detail={"username": b.get("username")})
    return {k: v for k, v in get_badge(b["badge_id"]).items() if k not in ("pin_salt", "pin_hash", "pin_iterations")}  # type: ignore


def evaluate_tap(badge_id: str, place_id: str) -> dict:
    """Pure grant/deny decision (no side effects)."""
    place = None
    try:
        place = get_place(place_id)
    except KeyError:
        return {"granted": False, "reason": "unknown_place", "place": None, "badge": None}
    if not place.get("active"):
        return {"granted": False, "reason": "place_inactive", "place": place, "badge": None}
    badge = get_badge(badge_id)
    if not badge:
        return {"granted": False, "reason": "unknown_badge", "place": place, "badge": None}
    if badge["status"] == "revoked":
        return {"granted": False, "reason": "badge_revoked", "place": place, "badge": badge}
    if badge["status"] == "lost":
        return {"granted": False, "reason": "badge_lost", "place": place, "badge": badge}
    if badge["status"] != "active":
        return {"granted": False, "reason": f"badge_{badge['status']}", "place": place, "badge": badge}
    if int(badge["clearance"]) < int(place["min_clearance"]):
        return {"granted": False, "reason": "insufficient_clearance", "place": place, "badge": badge}
    roles = place.get("required_roles") or []
    if roles:
        from scripts.access_control import load_users
        urec = load_users().get(badge.get("username") or "") or {}
        role = urec.get("role")
        if role not in roles:
            return {"granted": False, "reason": "role_not_allowed", "place": place, "badge": badge}
    return {"granted": True, "reason": "ok", "place": place, "badge": badge}


def record_tap(badge_id: str, place_id: str, actor: dict | None = None,
               create_incident_on_hs_deny: bool = False) -> dict:
    """Evaluate + persist event + audit + update last_seen."""
    init_db()
    decision = evaluate_tap(badge_id, place_id)
    badge = decision.get("badge") or {}
    username = (badge or {}).get("username")
    eid = "BEV-" + uuid.uuid4().hex[:8].upper()
    result = "grant" if decision["granted"] else "deny"
    with _conn() as c:
        c.execute(
            "INSERT INTO badge_events (id, ts, badge_id, username, place_id, result, reason, actor, detail) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (eid, _now_iso(), (badge or {}).get("badge_id") or badge_id.strip().upper(),
             username, place_id, result, decision["reason"],
             (actor or {}).get("username") if actor else "system",
             json.dumps({"zone": (decision.get("place") or {}).get("zone_level")})),
        )
        if badge and decision["granted"]:
            c.execute("UPDATE badges SET last_seen=? WHERE badge_id=?", (_now_iso(), badge["badge_id"]))
        elif badge and not decision["granted"] and badge.get("badge_id"):
            c.execute("UPDATE badges SET last_seen=? WHERE badge_id=?", (_now_iso(), badge["badge_id"]))
        c.commit()
    audit.log_event(
        actor or {"username": username or "anonymous", "role": None},
        f"badges.tap.{result}",
        f"place:{place_id}",
        outcome="success" if decision["granted"] else "denied",
        detail={"badge_id": badge_id, "reason": decision["reason"], "event_id": eid},
    )
    out = {
        "event_id": eid,
        "granted": decision["granted"],
        "reason": decision["reason"],
        "badge_id": (badge or {}).get("badge_id") or badge_id,
        "username": username,
        "place_id": place_id,
        "place_name": (decision.get("place") or {}).get("name"),
        "zone_level": (decision.get("place") or {}).get("zone_level"),
    }
    if (
        create_incident_on_hs_deny
        and not decision["granted"]
        and (decision.get("place") or {}).get("zone_level") == "high-security"
    ):
        try:
            from . import security as sec
            stub_user = actor or {"username": "system", "role": "security"}
            a = sec.raise_alert(
                stub_user,
                ward_id="LOBBY",
                code_type="code_grey",
                location=f"Badge deny @ {place_id}",
                severity="medium",
                detail=f"Auto stub from badge deny ({decision['reason']}) badge={badge_id}",
            )
            out["incident_id"] = a.get("id")
        except Exception:
            out["incident_id"] = None
    return out


def recent_events(limit: int = 50, place_id: str | None = None) -> list[dict]:
    init_db()
    with _conn() as c:
        if place_id:
            rows = c.execute(
                "SELECT * FROM badge_events WHERE place_id=? ORDER BY ts DESC LIMIT ?",
                (place_id, limit),
            ).fetchall()
        else:
            rows = c.execute(
                "SELECT * FROM badge_events ORDER BY ts DESC LIMIT ?", (limit,)
            ).fetchall()
    return [dict(r) for r in rows]


def authenticate_badge(badge_id: str, pin: str | None = None) -> dict | None:
    """Map badge → user for console login. Returns user dict or None."""
    if not allow_badge_login():
        return None
    init_db()
    badge = get_badge(badge_id)
    if not badge:
        audit.log_event({"username": "anonymous", "role": None}, "badges.login", f"badge:{badge_id}", "denied",
                        detail={"reason": "unknown_badge"})
        return None
    if badge["status"] != "active":
        audit.log_event({"username": badge.get("username") or "anonymous", "role": None},
                        "badges.login", f"badge:{badge['badge_id']}", "denied",
                        detail={"reason": f"badge_{badge['status']}"})
        return None
    username = badge.get("username")
    if not username:
        audit.log_event({"username": "anonymous", "role": None}, "badges.login", f"badge:{badge['badge_id']}", "denied",
                        detail={"reason": "unassigned"})
        return None
    from scripts.access_control import load_users
    urec = load_users().get(username)
    if not urec or urec.get("disabled"):
        audit.log_event({"username": username, "role": None}, "badges.login", f"badge:{badge['badge_id']}", "denied",
                        detail={"reason": "user_disabled_or_missing"})
        return None
    role = urec["role"]
    needs_pin = role in PIN_REQUIRED_ROLES or bool(badge.get("pin_hash"))
    if needs_pin:
        pin_rec = None
        if badge.get("pin_hash"):
            pin_rec = {
                "salt": badge["pin_salt"],
                "hash": badge["pin_hash"],
                "iterations": badge.get("pin_iterations") or PIN_ITERATIONS,
            }
        if not pin_rec or not verify_pin(pin or "", pin_rec):
            audit.log_event({"username": username, "role": role}, "badges.login", f"badge:{badge['badge_id']}", "denied",
                            detail={"reason": "bad_pin"})
            return None
    with _conn() as c:
        c.execute("UPDATE badges SET last_seen=? WHERE badge_id=?", (_now_iso(), badge["badge_id"]))
        c.commit()
    user = {
        "username": username,
        "role": role,
        "department": urec.get("department"),
        "display_name": urec.get("display_name"),
    }
    audit.log_event(user, "badges.login", f"badge:{badge['badge_id']}", "success")
    return user
