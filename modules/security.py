"""Security & Safety — panic alerts, incident lifecycle, CCTV registry stubs (SYNTHETIC).

Hospital emergency codes (operational routing only — no clinical advice):
  Code Grey  — aggressive / combative person
  Code Silver — weapon / active threat
  Code Red   — fire
  Code Pink  — infant / child abduction
  Code Orange — external disaster / hazmat
  Code Blue  — medical emergency response routing only (NOT clinical guidance)

CCTV: registry + VMS adapter stub (Genetec/Milestone); no live feeds.
Notifications: SMS/pager/overhead paging adapter stub — NOT WIRED.
"""
from __future__ import annotations
import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import audit

DB_PATH = Path(__file__).resolve().parent / "data" / "security.sqlite"
ACK_ESCALATION_MINUTES = 3  # escalate if not acknowledged

CODE_TYPES = [
    {"id": "code_grey", "label": "Code Grey — aggressive / combative person", "severity_default": "high"},
    {"id": "code_silver", "label": "Code Silver — weapon / active threat", "severity_default": "critical"},
    {"id": "code_red", "label": "Code Red — fire", "severity_default": "critical"},
    {"id": "code_pink", "label": "Code Pink — infant / child abduction", "severity_default": "critical"},
    {"id": "code_orange", "label": "Code Orange — external disaster / hazmat", "severity_default": "high"},
    {"id": "code_blue", "label": "Code Blue — medical response routing only (no clinical advice)", "severity_default": "high"},
]

SEVERITIES = ("low", "medium", "high", "critical")
STATUSES = ("raised", "acknowledged", "responding", "resolved")

# Wards / zones for panic + cameras (aligned with bed wards + public areas)
WARDS = [
    {"id": "W-ICU", "name": "ICU"}, {"id": "W-HDU", "name": "HDU"},
    {"id": "W-ER", "name": "Emergency"}, {"id": "W-MSA", "name": "MedSurg A"},
    {"id": "W-MSB", "name": "MedSurg B"}, {"id": "W-PED", "name": "Pediatrics"},
    {"id": "W-SUR", "name": "Surgical"}, {"id": "W-CAR", "name": "Cardiology"},
    {"id": "W-ORT", "name": "Orthopedics"}, {"id": "W-ISO", "name": "Isolation"},
    {"id": "LOBBY", "name": "Main Lobby"}, {"id": "PARKING", "name": "Parking Garage"},
]

# Camera registry — no patient-room cameras by default (privacy)
CAMERAS = [
    {"id": "CAM-ER-01", "ward_id": "W-ER", "zone": "ER triage hallway", "privacy": "public_corridor",
     "rtsp_url": "", "hls_url": "", "vms": "genetec"},
    {"id": "CAM-ER-02", "ward_id": "W-ER", "zone": "ER ambulance bay", "privacy": "exterior",
     "rtsp_url": "", "hls_url": "", "vms": "genetec"},
    {"id": "CAM-ICU-DESK", "ward_id": "W-ICU", "zone": "ICU nursing station", "privacy": "staff_area",
     "rtsp_url": "", "hls_url": "", "vms": "milestone"},
    {"id": "CAM-LOBBY-01", "ward_id": "LOBBY", "zone": "Main entrance", "privacy": "public_corridor",
     "rtsp_url": "", "hls_url": "", "vms": "milestone"},
    {"id": "CAM-PARK-01", "ward_id": "PARKING", "zone": "Garage level 1", "privacy": "exterior",
     "rtsp_url": "", "hls_url": "", "vms": "genetec"},
    {"id": "CAM-PED-HALL", "ward_id": "W-PED", "zone": "Peds corridor (not rooms)", "privacy": "public_corridor",
     "rtsp_url": "", "hls_url": "", "vms": "genetec"},
]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso() -> str:
    return _now().isoformat(timespec="seconds")


def _conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(DB_PATH))
    c.row_factory = sqlite3.Row
    return c


def init_db(reset: bool = False) -> None:
    with _conn() as c:
        if reset:
            for t in ("alert_events", "alerts", "camera_access_log", "cameras"):
                c.execute(f"DROP TABLE IF EXISTS {t}")
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS alerts (
              id TEXT PRIMARY KEY,
              ward_id TEXT NOT NULL,
              location TEXT,
              code_type TEXT NOT NULL,
              severity TEXT NOT NULL,
              status TEXT NOT NULL,
              raised_by TEXT NOT NULL,
              raised_at TEXT NOT NULL,
              acknowledged_by TEXT, acknowledged_at TEXT,
              responding_by TEXT, responding_at TEXT,
              resolved_by TEXT, resolved_at TEXT,
              escalated INTEGER NOT NULL DEFAULT 0,
              escalated_at TEXT,
              incident_notes TEXT,
              detail TEXT
            );
            CREATE TABLE IF NOT EXISTS alert_events (
              id TEXT PRIMARY KEY, alert_id TEXT NOT NULL,
              ts TEXT NOT NULL, actor TEXT, action TEXT, detail TEXT
            );
            CREATE TABLE IF NOT EXISTS cameras (
              id TEXT PRIMARY KEY, ward_id TEXT, zone TEXT, privacy TEXT,
              rtsp_url TEXT, hls_url TEXT, vms TEXT, enabled INTEGER DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS camera_access_log (
              id TEXT PRIMARY KEY, camera_id TEXT, user TEXT, role TEXT,
              ts TEXT, action TEXT
            );
            """
        )
        if c.execute("SELECT COUNT(*) FROM cameras").fetchone()[0] == 0:
            for cam in CAMERAS:
                c.execute(
                    "INSERT INTO cameras VALUES (?,?,?,?,?,?,?,1)",
                    (cam["id"], cam["ward_id"], cam["zone"], cam["privacy"],
                     cam["rtsp_url"], cam["hls_url"], cam["vms"]),
                )
        c.commit()


def code_types() -> list[dict]:
    return list(CODE_TYPES)


def wards() -> list[dict]:
    return list(WARDS)


def raise_alert(user: dict, ward_id: str, code_type: str, location: str = "",
                severity: str | None = None, detail: str = "") -> dict:
    """Any logged-in staff can raise. Code Blue is routing-only — no clinical content."""
    init_db()
    ct = next((c for c in CODE_TYPES if c["id"] == code_type), None)
    if not ct:
        raise ValueError("unknown code_type")
    if not ward_id:
        raise ValueError("ward required")
    sev = severity or ct["severity_default"]
    if sev not in SEVERITIES:
        raise ValueError("bad severity")
    aid = "ALT-" + uuid.uuid4().hex[:8].upper()
    now = _now_iso()
    with _conn() as c:
        c.execute(
            """INSERT INTO alerts
               (id, ward_id, location, code_type, severity, status, raised_by, raised_at, incident_notes, detail)
               VALUES (?,?,?,?,?,'raised',?,?, '', ?)""",
            (aid, ward_id, location or "", code_type, sev, user["username"], now, detail or ""),
        )
        c.execute("INSERT INTO alert_events VALUES (?,?,?,?,?,?)",
                  ("EV-" + uuid.uuid4().hex[:8].upper(), aid, now, user["username"], "raised",
                   json.dumps({"code_type": code_type, "ward_id": ward_id})))
        c.commit()
    audit.log_event(user, "security.alert.raise", f"alert:{aid}", "success",
                    detail={"ward_id": ward_id, "code_type": code_type, "severity": sev})
    # stub notify
    notify_stub(aid, "raise", {"ward_id": ward_id, "code_type": code_type})
    return get_alert(aid)


def _transition(user: dict, alert_id: str, new_status: str, perm: str, actor_fields: dict) -> dict:
    from .permissions_ext import can
    if not can(user, perm):
        raise PermissionError(f"lacks {perm}")
    a = get_alert(alert_id)
    order = list(STATUSES)
    if a["status"] == "resolved":
        raise ValueError("already resolved")
    cur_i = order.index(a["status"])
    new_i = order.index(new_status)
    if new_i != cur_i + 1:
        raise ValueError(f"cannot go from {a['status']} to {new_status}")
    now = _now_iso()
    sets = ["status=?", ""]
    # build update
    cols = ["status=?"]
    args: list[Any] = [new_status]
    for k, v in actor_fields.items():
        cols.append(f"{k}=?")
        args.append(v)
    args.append(alert_id)
    with _conn() as c:
        c.execute(f"UPDATE alerts SET {', '.join(cols)} WHERE id=?", args)
        c.execute("INSERT INTO alert_events VALUES (?,?,?,?,?,?)",
                  ("EV-" + uuid.uuid4().hex[:8].upper(), alert_id, now, user["username"], new_status, "{}"))
        c.commit()
    audit.log_event(user, f"security.alert.{new_status}", f"alert:{alert_id}", "success")
    notify_stub(alert_id, new_status, {})
    return get_alert(alert_id)


def acknowledge(user: dict, alert_id: str) -> dict:
    now = _now_iso()
    return _transition(user, alert_id, "acknowledged", "security.respond",
                       {"acknowledged_by": user["username"], "acknowledged_at": now})


def responding(user: dict, alert_id: str) -> dict:
    now = _now_iso()
    return _transition(user, alert_id, "responding", "security.respond",
                       {"responding_by": user["username"], "responding_at": now})


def resolve(user: dict, alert_id: str, incident_notes: str = "") -> dict:
    from .permissions_ext import can
    if not can(user, "security.respond") and not can(user, "security.resolve"):
        raise PermissionError("lacks resolve")
    a = get_alert(alert_id)
    if a["status"] not in ("responding", "acknowledged"):
        # allow resolve from responding primarily; also from acknowledged for speed
        if a["status"] != "acknowledged":
            raise ValueError(f"cannot resolve from {a['status']}")
    now = _now_iso()
    with _conn() as c:
        if a["status"] == "acknowledged":
            # skip responding for simple close — record both
            c.execute(
                """UPDATE alerts SET status='resolved', responding_by=COALESCE(responding_by,?),
                   responding_at=COALESCE(responding_at,?), resolved_by=?, resolved_at=?,
                   incident_notes=? WHERE id=?""",
                (user["username"], now, user["username"], now, incident_notes or "", alert_id),
            )
        else:
            c.execute(
                """UPDATE alerts SET status='resolved', resolved_by=?, resolved_at=?, incident_notes=? WHERE id=?""",
                (user["username"], now, incident_notes or a.get("incident_notes") or "", alert_id),
            )
        c.execute("INSERT INTO alert_events VALUES (?,?,?,?,?,?)",
                  ("EV-" + uuid.uuid4().hex[:8].upper(), alert_id, now, user["username"], "resolved",
                   json.dumps({"notes": (incident_notes or "")[:200]})))
        c.commit()
    audit.log_event(user, "security.alert.resolve", f"alert:{alert_id}", "success")
    notify_stub(alert_id, "resolved", {})
    return get_alert(alert_id)


def update_notes(user: dict, alert_id: str, notes: str) -> dict:
    from .permissions_ext import can
    if not can(user, "security.respond"):
        raise PermissionError("lacks security.respond")
    with _conn() as c:
        c.execute("UPDATE alerts SET incident_notes=? WHERE id=?", (notes, alert_id))
        c.commit()
    audit.log_event(user, "security.alert.notes", f"alert:{alert_id}", "success")
    return get_alert(alert_id)


def check_escalations(minutes: int | None = None) -> list[dict]:
    """Mark unacked alerts past timer as escalated. Call from board poll."""
    init_db()
    mins = minutes if minutes is not None else ACK_ESCALATION_MINUTES
    cutoff = _now() - timedelta(minutes=mins)
    escalated = []
    with _conn() as c:
        rows = c.execute("SELECT * FROM alerts WHERE status='raised' AND escalated=0").fetchall()
        for r in rows:
            raised = datetime.fromisoformat(r["raised_at"])
            if raised.tzinfo is None:
                raised = raised.replace(tzinfo=timezone.utc)
            if raised <= cutoff:
                now = _now_iso()
                c.execute("UPDATE alerts SET escalated=1, escalated_at=? WHERE id=?", (now, r["id"]))
                c.execute("INSERT INTO alert_events VALUES (?,?,?,?,?,?)",
                          ("EV-" + uuid.uuid4().hex[:8].upper(), r["id"], now, "system", "escalated",
                           json.dumps({"after_minutes": mins})))
                escalated.append(r["id"])
                audit.log_event({"username": "system", "role": "system"}, "security.alert.escalate",
                                f"alert:{r['id']}", "success", detail={"after_minutes": mins})
                notify_stub(r["id"], "escalate", {"after_minutes": mins})
        c.commit()
    return escalated


def get_alert(alert_id: str) -> dict:
    init_db()
    with _conn() as c:
        r = c.execute("SELECT * FROM alerts WHERE id=?", (alert_id,)).fetchone()
        if not r:
            raise KeyError(alert_id)
        a = dict(r)
        a["escalated"] = bool(a["escalated"])
        a["events"] = [dict(e) for e in c.execute(
            "SELECT * FROM alert_events WHERE alert_id=? ORDER BY ts", (alert_id,)).fetchall()]
    a["metrics"] = _metrics(a)
    a["code_label"] = next((c["label"] for c in CODE_TYPES if c["id"] == a["code_type"]), a["code_type"])
    return a


def _metrics(a: dict) -> dict:
    def parse(s):
        if not s:
            return None
        t = datetime.fromisoformat(s)
        return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    raised = parse(a.get("raised_at"))
    ack = parse(a.get("acknowledged_at"))
    resp = parse(a.get("responding_at"))
    res = parse(a.get("resolved_at"))
    def mins(a, b):
        return round((b - a).total_seconds() / 60.0, 2) if a and b else None
    return {
        "ack_minutes": mins(raised, ack),
        "respond_minutes": mins(raised, resp),
        "resolve_minutes": mins(raised, res),
    }


def list_alerts(active_only: bool = False, ward_id: str | None = None, limit: int = 100) -> list[dict]:
    init_db()
    check_escalations()
    with _conn() as c:
        q = "SELECT * FROM alerts WHERE 1=1"
        args: list[Any] = []
        if active_only:
            q += " AND status != 'resolved'"
        if ward_id:
            q += " AND ward_id=?"; args.append(ward_id)
        q += " ORDER BY raised_at DESC LIMIT ?"
        args.append(limit)
        rows = [dict(r) for r in c.execute(q, args).fetchall()]
    for a in rows:
        a["escalated"] = bool(a["escalated"])
        a["code_label"] = next((c["label"] for c in CODE_TYPES if c["id"] == a["code_type"]), a["code_type"])
        a["metrics"] = _metrics(a)
    return rows


def list_cameras(user: dict) -> list[dict]:
    """Role-restricted; patient-room cameras excluded by design (none in registry)."""
    from .permissions_ext import can
    init_db()
    if not can(user, "security.cctv.view"):
        raise PermissionError("lacks security.cctv.view")
    with _conn() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM cameras WHERE enabled=1").fetchall()]
    # privacy: never return patient_room even if misconfigured
    rows = [r for r in rows if r.get("privacy") != "patient_room"]
    for r in rows:
        r["feed_status"] = "no_feed_connected"
        r["placeholder"] = "No feed connected — configure RTSP/HLS or VMS adapter (stub)"
    return rows


def view_camera(user: dict, camera_id: str) -> dict:
    from .permissions_ext import can
    if not can(user, "security.cctv.view"):
        raise PermissionError("lacks security.cctv.view")
    init_db()
    with _conn() as c:
        cam = c.execute("SELECT * FROM cameras WHERE id=?", (camera_id,)).fetchone()
        if not cam:
            raise KeyError(camera_id)
        cam = dict(cam)
        if cam.get("privacy") == "patient_room":
            audit.log_event(user, "security.cctv.denied", f"camera:{camera_id}", "denied",
                            detail={"reason": "patient_room"})
            raise PermissionError("patient-room cameras disabled by privacy policy")
        c.execute("INSERT INTO camera_access_log VALUES (?,?,?,?,?,?)",
                  ("CA-" + uuid.uuid4().hex[:8].upper(), camera_id, user["username"],
                   user.get("role"), _now_iso(), "view"))
        c.commit()
    audit.log_event(user, "security.cctv.view", f"camera:{camera_id}", "success",
                    detail={"zone": cam.get("zone"), "vms": cam.get("vms")})
    cam["feed_status"] = "no_feed_connected"
    cam["vms_adapter"] = vms_adapter_stub(cam.get("vms") or "genetec")
    return cam


def vms_adapter_stub(vendor: str = "genetec") -> dict:
    """STUB adapter for Genetec / Milestone VMS — not connected."""
    return {
        "vendor": vendor,
        "wired": False,
        "interfaces": ["RTSP", "HLS", "vendor_SDK"],
        "note": f"STUB VMS adapter ({vendor}) — configure URL in camera registry; no live stream in demo.",
    }


def notify_stub(alert_id: str, event: str, payload: dict) -> dict:
    """STUB: SMS / pager / overhead paging — NOT WIRED to any real gateway."""
    return {
        "wired": False,
        "channels": ["sms", "pager", "overhead_paging"],
        "alert_id": alert_id,
        "event": event,
        "payload": payload,
        "note": "Notification adapter stub — not sent.",
    }
