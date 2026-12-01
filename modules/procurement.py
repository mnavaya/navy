"""Morut procurement — requisitions, approvals, POs (SYNTHETIC / EXAMPLE catalog).

No real supplier ordering. Integration stub: supplier_email_edi_punchout (not wired).
Storage: SQLite at modules/data/procurement.sqlite
"""
from __future__ import annotations
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import audit

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(__file__).resolve().parent / "data" / "procurement.sqlite"

# --- thresholds / config ---
ADMIN_APPROVAL_THRESHOLD = 5000.0  # USD — above this needs admin after finance
BUDGET_HARD_STOP = True  # finance cannot approve if would exceed monthly budget

DEPARTMENTS = [
    {"id": "kitchen", "name": "Kitchen / Food Services", "categories": ["food", "disposables"]},
    {"id": "pharmacy", "name": "Pharmacy", "categories": ["pharma", "medical_supply"]},
    {"id": "er", "name": "Emergency (ER)", "categories": ["medical_supply", "disposables"]},
    {"id": "icu", "name": "ICU", "categories": ["medical_supply", "disposables"]},
    {"id": "medsurg", "name": "MedSurg", "categories": ["medical_supply", "disposables"]},
    {"id": "facilities", "name": "Facilities", "categories": ["facilities", "disposables"]},
    {"id": "lab", "name": "Laboratory", "categories": ["lab", "medical_supply"]},
]

# EXAMPLE catalog — not real quotes
SUPPLIERS = [
    {"id": "sysco", "name": "Sysco (EXAMPLE)", "categories": ["food", "disposables"],
     "integration": "supplier_email_edi_punchout", "note": "EXAMPLE catalog — not a live Sysco connection"},
    {"id": "medline", "name": "Medline (EXAMPLE)", "categories": ["medical_supply", "disposables"],
     "integration": "supplier_email_edi_punchout", "note": "EXAMPLE catalog"},
    {"id": "mckesson", "name": "McKesson (EXAMPLE)", "categories": ["pharma", "medical_supply"],
     "integration": "supplier_email_edi_punchout", "note": "EXAMPLE catalog"},
    {"id": "cardinal", "name": "Cardinal Health (EXAMPLE)", "categories": ["pharma", "medical_supply"],
     "integration": "supplier_email_edi_punchout", "note": "EXAMPLE catalog"},
    {"id": "owens", "name": "Owens & Minor (EXAMPLE)", "categories": ["medical_supply", "disposables"],
     "integration": "supplier_email_edi_punchout", "note": "EXAMPLE catalog"},
    {"id": "fisher", "name": "Fisher Scientific (EXAMPLE)", "categories": ["lab"],
     "integration": "supplier_email_edi_punchout", "note": "EXAMPLE catalog"},
    {"id": "grainger", "name": "Grainger (EXAMPLE)", "categories": ["facilities"],
     "integration": "supplier_email_edi_punchout", "note": "EXAMPLE catalog"},
]

CATALOG = [
    # food / sysco
    {"sku": "FOOD-CHKN-001", "name": "Chicken breast case (EXAMPLE)", "supplier_id": "sysco", "category": "food", "unit": "case", "unit_price": 86.50},
    {"sku": "FOOD-RICE-002", "name": "Rice 25lb bag (EXAMPLE)", "supplier_id": "sysco", "category": "food", "unit": "bag", "unit_price": 22.00},
    {"sku": "FOOD-MILK-003", "name": "Milk 5gal bag-in-box (EXAMPLE)", "supplier_id": "sysco", "category": "food", "unit": "box", "unit_price": 18.75},
    {"sku": "FOOD-PROD-004", "name": "Produce mix weekly crate (EXAMPLE)", "supplier_id": "sysco", "category": "food", "unit": "crate", "unit_price": 120.00},
    {"sku": "DISP-NAP-010", "name": "Napkins case (EXAMPLE)", "supplier_id": "sysco", "category": "disposables", "unit": "case", "unit_price": 34.00},
    # medical
    {"sku": "MED-GLV-100", "name": "Nitrile gloves M (EXAMPLE)", "supplier_id": "medline", "category": "medical_supply", "unit": "box", "unit_price": 12.40},
    {"sku": "MED-IVS-101", "name": "IV start kit (EXAMPLE)", "supplier_id": "medline", "category": "medical_supply", "unit": "each", "unit_price": 3.85},
    {"sku": "MED-GWN-102", "name": "Isolation gown (EXAMPLE)", "supplier_id": "owens", "category": "medical_supply", "unit": "each", "unit_price": 1.95},
    {"sku": "MED-SYR-103", "name": "Syringe 10mL sterile (EXAMPLE)", "supplier_id": "cardinal", "category": "medical_supply", "unit": "box", "unit_price": 28.00},
    # pharma
    {"sku": "RX-NS-200", "name": "0.9% NaCl 1000mL (EXAMPLE)", "supplier_id": "mckesson", "category": "pharma", "unit": "bag", "unit_price": 4.20},
    {"sku": "RX-APAP-201", "name": "Acetaminophen 500mg unit-dose (EXAMPLE)", "supplier_id": "cardinal", "category": "pharma", "unit": "box", "unit_price": 16.50},
    # lab
    {"sku": "LAB-TIP-300", "name": "Pipette tips rack (EXAMPLE)", "supplier_id": "fisher", "category": "lab", "unit": "rack", "unit_price": 45.00},
    {"sku": "LAB-TUB-301", "name": "Blood collection tubes (EXAMPLE)", "supplier_id": "fisher", "category": "lab", "unit": "box", "unit_price": 52.00},
    # facilities
    {"sku": "FAC-FLT-400", "name": "HVAC filter 20x25 (EXAMPLE)", "supplier_id": "grainger", "category": "facilities", "unit": "each", "unit_price": 14.25},
    {"sku": "FAC-BLB-401", "name": "LED lamp pack (EXAMPLE)", "supplier_id": "grainger", "category": "facilities", "unit": "pack", "unit_price": 39.00},
]

# monthly budgets USD (synthetic)
DEFAULT_BUDGETS = {
    "kitchen": 45000, "pharmacy": 180000, "er": 35000, "icu": 42000,
    "medsurg": 55000, "facilities": 28000, "lab": 40000,
}

STATUSES = (
    "draft", "submitted", "dept_approved", "finance_approved", "admin_approved",
    "po_issued", "partially_received", "received", "closed", "rejected",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(DB_PATH))
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c


def init_db(reset: bool = False) -> None:
    with _conn() as c:
        if reset:
            for t in ("receipts", "po_lines", "purchase_orders", "req_lines", "requisitions", "budgets", "catalog", "suppliers", "departments"):
                c.execute(f"DROP TABLE IF EXISTS {t}")
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS departments (
              id TEXT PRIMARY KEY, name TEXT NOT NULL, categories TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS suppliers (
              id TEXT PRIMARY KEY, name TEXT NOT NULL, categories TEXT NOT NULL,
              integration TEXT, note TEXT
            );
            CREATE TABLE IF NOT EXISTS catalog (
              sku TEXT PRIMARY KEY, name TEXT NOT NULL, supplier_id TEXT NOT NULL,
              category TEXT NOT NULL, unit TEXT, unit_price REAL NOT NULL,
              FOREIGN KEY(supplier_id) REFERENCES suppliers(id)
            );
            CREATE TABLE IF NOT EXISTS budgets (
              department_id TEXT NOT NULL, year_month TEXT NOT NULL,
              budget_usd REAL NOT NULL, PRIMARY KEY(department_id, year_month)
            );
            CREATE TABLE IF NOT EXISTS requisitions (
              id TEXT PRIMARY KEY,
              department_id TEXT NOT NULL,
              requester TEXT NOT NULL,
              title TEXT NOT NULL,
              status TEXT NOT NULL,
              total_usd REAL NOT NULL DEFAULT 0,
              needs_admin INTEGER NOT NULL DEFAULT 0,
              rejection_reason TEXT,
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL,
              submitted_at TEXT,
              dept_approved_by TEXT, dept_approved_at TEXT,
              finance_approved_by TEXT, finance_approved_at TEXT,
              admin_approved_by TEXT, admin_approved_at TEXT,
              notes TEXT
            );
            CREATE TABLE IF NOT EXISTS req_lines (
              id TEXT PRIMARY KEY, requisition_id TEXT NOT NULL,
              sku TEXT NOT NULL, description TEXT, supplier_id TEXT,
              qty REAL NOT NULL, unit_price REAL NOT NULL, line_total REAL NOT NULL,
              FOREIGN KEY(requisition_id) REFERENCES requisitions(id)
            );
            CREATE TABLE IF NOT EXISTS purchase_orders (
              po_number TEXT PRIMARY KEY,
              requisition_id TEXT NOT NULL UNIQUE,
              supplier_id TEXT NOT NULL,
              department_id TEXT NOT NULL,
              status TEXT NOT NULL,
              total_usd REAL NOT NULL,
              issued_at TEXT NOT NULL,
              issued_by TEXT,
              notes TEXT,
              FOREIGN KEY(requisition_id) REFERENCES requisitions(id)
            );
            CREATE TABLE IF NOT EXISTS po_lines (
              id TEXT PRIMARY KEY, po_number TEXT NOT NULL,
              sku TEXT, description TEXT, qty REAL, unit_price REAL, line_total REAL,
              qty_received REAL NOT NULL DEFAULT 0,
              FOREIGN KEY(po_number) REFERENCES purchase_orders(po_number)
            );
            CREATE TABLE IF NOT EXISTS receipts (
              id TEXT PRIMARY KEY, po_number TEXT NOT NULL,
              received_by TEXT, received_at TEXT, lines_json TEXT, note TEXT
            );
            """
        )
        # seed reference data if empty
        if c.execute("SELECT COUNT(*) FROM departments").fetchone()[0] == 0:
            for d in DEPARTMENTS:
                c.execute("INSERT INTO departments VALUES (?,?,?)",
                          (d["id"], d["name"], json.dumps(d["categories"])))
            for s in SUPPLIERS:
                c.execute("INSERT INTO suppliers VALUES (?,?,?,?,?)",
                          (s["id"], s["name"], json.dumps(s["categories"]), s["integration"], s["note"]))
            for i in CATALOG:
                c.execute("INSERT INTO catalog VALUES (?,?,?,?,?,?)",
                          (i["sku"], i["name"], i["supplier_id"], i["category"], i["unit"], i["unit_price"]))
        ym = datetime.now(timezone.utc).strftime("%Y-%m")
        for dept, amt in DEFAULT_BUDGETS.items():
            c.execute(
                "INSERT OR IGNORE INTO budgets(department_id, year_month, budget_usd) VALUES (?,?,?)",
                (dept, ym, amt),
            )
        c.commit()


def _row(r: sqlite3.Row | None) -> dict | None:
    return dict(r) if r else None


def list_departments() -> list[dict]:
    init_db()
    with _conn() as c:
        rows = c.execute("SELECT * FROM departments ORDER BY name").fetchall()
    out = []
    for r in rows:
        d = dict(r); d["categories"] = json.loads(d["categories"]); out.append(d)
    return out


def list_suppliers(department_id: str | None = None) -> list[dict]:
    init_db()
    depts = {d["id"]: d for d in list_departments()}
    with _conn() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM suppliers").fetchall()]
    for r in rows:
        r["categories"] = json.loads(r["categories"])
    if department_id and department_id in depts:
        allowed = set(depts[department_id]["categories"])
        rows = [r for r in rows if allowed.intersection(r["categories"])]
    return rows


def list_catalog(department_id: str | None = None, supplier_id: str | None = None) -> list[dict]:
    init_db()
    depts = {d["id"]: d for d in list_departments()}
    with _conn() as c:
        q = "SELECT * FROM catalog WHERE 1=1"
        args: list[Any] = []
        if supplier_id:
            q += " AND supplier_id=?"; args.append(supplier_id)
        rows = [dict(r) for r in c.execute(q, args).fetchall()]
    if department_id and department_id in depts:
        allowed = set(depts[department_id]["categories"])
        rows = [r for r in rows if r["category"] in allowed]
    for r in rows:
        r["label"] = f"{r['name']} — EXAMPLE ${r['unit_price']:.2f}/{r['unit']}"
    return rows


def budget_for(department_id: str, year_month: str | None = None) -> dict:
    init_db()
    ym = year_month or datetime.now(timezone.utc).strftime("%Y-%m")
    with _conn() as c:
        b = c.execute("SELECT * FROM budgets WHERE department_id=? AND year_month=?",
                      (department_id, ym)).fetchone()
        budget = float(b["budget_usd"]) if b else float(DEFAULT_BUDGETS.get(department_id, 0))
        # committed = finance_approved or later (not rejected/draft/submitted/dept only)
        rows = c.execute(
            """SELECT COALESCE(SUM(total_usd),0) AS spent FROM requisitions
               WHERE department_id=? AND status IN
               ('finance_approved','admin_approved','po_issued','partially_received','received','closed')
               AND substr(COALESCE(finance_approved_at, created_at),1,7)=?""",
            (department_id, ym),
        ).fetchone()
        spent = float(rows["spent"] or 0)
    return {"department_id": department_id, "year_month": ym, "budget_usd": budget,
            "spent_usd": spent, "remaining_usd": budget - spent, "pct_used": round(100 * spent / budget, 1) if budget else None}


def _recalc_total(c: sqlite3.Connection, req_id: str) -> float:
    tot = c.execute("SELECT COALESCE(SUM(line_total),0) FROM req_lines WHERE requisition_id=?",
                    (req_id,)).fetchone()[0]
    needs_admin = 1 if float(tot) > ADMIN_APPROVAL_THRESHOLD else 0
    c.execute("UPDATE requisitions SET total_usd=?, needs_admin=?, updated_at=? WHERE id=?",
              (float(tot), needs_admin, _now(), req_id))
    return float(tot)


def create_requisition(user: dict, title: str, department_id: str | None = None, notes: str = "") -> dict:
    init_db()
    dept = department_id or user.get("department")
    if not dept:
        raise ValueError("department required")
    if user.get("role") == "requester" and user.get("department") and user["department"] != dept:
        raise PermissionError("requester cannot create for another department")
    rid = "REQ-" + uuid.uuid4().hex[:8].upper()
    now = _now()
    with _conn() as c:
        c.execute(
            """INSERT INTO requisitions
               (id, department_id, requester, title, status, total_usd, needs_admin, created_at, updated_at, notes)
               VALUES (?,?,?,?, 'draft', 0, 0, ?, ?, ?)""",
            (rid, dept, user["username"], title.strip() or "Untitled", now, now, notes),
        )
        c.commit()
    audit.log_event(user, "procurement.create", f"requisition:{rid}", "success",
                    detail={"department_id": dept, "title": title})
    return get_requisition(rid)


def add_line(user: dict, req_id: str, sku: str, qty: float) -> dict:
    init_db()
    req = get_requisition(req_id)
    _assert_owner_or_editor(user, req)
    if req["status"] not in ("draft", "rejected"):
        raise ValueError("can only edit draft/rejected requisitions")
    with _conn() as c:
        item = c.execute("SELECT * FROM catalog WHERE sku=?", (sku,)).fetchone()
        if not item:
            raise ValueError("unknown SKU")
        item = dict(item)
        # department category restriction
        dept = c.execute("SELECT categories FROM departments WHERE id=?", (req["department_id"],)).fetchone()
        allowed = set(json.loads(dept["categories"]))
        if item["category"] not in allowed:
            raise ValueError(f"category {item['category']} not allowed for department {req['department_id']}")
        qty = float(qty)
        if qty <= 0:
            raise ValueError("qty must be > 0")
        lid = "L-" + uuid.uuid4().hex[:8].upper()
        lt = round(qty * float(item["unit_price"]), 2)
        c.execute(
            """INSERT INTO req_lines VALUES (?,?,?,?,?,?,?,?)""",
            (lid, req_id, sku, item["name"], item["supplier_id"], qty, float(item["unit_price"]), lt),
        )
        _recalc_total(c, req_id)
        c.commit()
    audit.log_event(user, "procurement.add_line", f"requisition:{req_id}", "success",
                    detail={"sku": sku, "qty": qty})
    return get_requisition(req_id)


def remove_line(user: dict, req_id: str, line_id: str) -> dict:
    req = get_requisition(req_id)
    _assert_owner_or_editor(user, req)
    if req["status"] not in ("draft", "rejected"):
        raise ValueError("can only edit draft/rejected")
    with _conn() as c:
        c.execute("DELETE FROM req_lines WHERE id=? AND requisition_id=?", (line_id, req_id))
        _recalc_total(c, req_id)
        c.commit()
    return get_requisition(req_id)


def submit_requisition(user: dict, req_id: str) -> dict:
    req = get_requisition(req_id)
    _assert_owner_or_editor(user, req)
    if req["status"] not in ("draft", "rejected"):
        raise ValueError("invalid status for submit")
    if not req["lines"]:
        raise ValueError("add at least one line")
    # single supplier per PO simplicity — allow multi-supplier req but PO split later; for v1 require one supplier
    suppliers = {ln["supplier_id"] for ln in req["lines"]}
    if len(suppliers) > 1:
        raise ValueError("v1: one supplier per requisition (split orders by supplier)")
    now = _now()
    with _conn() as c:
        c.execute(
            """UPDATE requisitions SET status='submitted', submitted_at=?, updated_at=?,
               rejection_reason=NULL, dept_approved_by=NULL, dept_approved_at=NULL,
               finance_approved_by=NULL, finance_approved_at=NULL,
               admin_approved_by=NULL, admin_approved_at=NULL WHERE id=?""",
            (now, now, req_id),
        )
        c.commit()
    audit.log_event(user, "procurement.submit", f"requisition:{req_id}", "success",
                    detail={"total_usd": req["total_usd"]})
    return get_requisition(req_id)


def _assert_owner_or_editor(user: dict, req: dict) -> None:
    if user.get("role") in ("admin",):
        return
    if req["requester"] != user.get("username") and user.get("role") != "dept_head":
        # dept_head of same dept can view but edit only requester for draft
        if user.get("role") == "requester":
            raise PermissionError("not your requisition")
    if user.get("role") == "requester" and req["requester"] != user.get("username"):
        raise PermissionError("not your requisition")


def _deny_self_approve(user: dict, req: dict) -> None:
    if req["requester"] == user.get("username"):
        raise PermissionError("segregation of duties: cannot approve own requisition")


def _deny_multi_level_approve(user: dict, req: dict) -> None:
    """Same user cannot approve more than one level of the same requisition (G8)."""
    uname = user.get("username")
    prior = [
        req.get("dept_approved_by"),
        req.get("finance_approved_by"),
        req.get("admin_approved_by"),
    ]
    if uname and uname in prior:
        raise PermissionError(
            "segregation of duties: same user cannot approve more than one level on a requisition"
        )


def approve_dept(user: dict, req_id: str) -> dict:
    from .permissions_ext import can
    if not can(user, "procurement.approve_dept"):
        raise PermissionError("lacks procurement.approve_dept")
    req = get_requisition(req_id)
    _deny_self_approve(user, req)
    _deny_multi_level_approve(user, req)
    if user.get("department") and user["department"] != req["department_id"] and user.get("role") != "admin":
        raise PermissionError("dept_head can only approve own department")
    if req["status"] != "submitted":
        raise ValueError("expected status submitted")
    now = _now()
    with _conn() as c:
        c.execute(
            """UPDATE requisitions SET status='dept_approved', dept_approved_by=?, dept_approved_at=?, updated_at=? WHERE id=?""",
            (user["username"], now, now, req_id),
        )
        c.commit()
    audit.log_event(user, "procurement.approve_dept", f"requisition:{req_id}", "success")
    return get_requisition(req_id)


def approve_finance(user: dict, req_id: str) -> dict:
    from .permissions_ext import can
    if not can(user, "procurement.approve_finance"):
        raise PermissionError("lacks procurement.approve_finance")
    req = get_requisition(req_id)
    _deny_self_approve(user, req)
    _deny_multi_level_approve(user, req)
    if req["status"] != "dept_approved":
        raise ValueError("expected status dept_approved")
    bud = budget_for(req["department_id"])
    if BUDGET_HARD_STOP and req["total_usd"] > bud["remaining_usd"] + 1e-6:
        audit.log_event(user, "procurement.approve_finance", f"requisition:{req_id}", "denied",
                        detail={"reason": "over_budget", "remaining": bud["remaining_usd"]})
        raise ValueError(f"over budget: need ${req['total_usd']:.2f}, remaining ${bud['remaining_usd']:.2f}")
    now = _now()
    # if under threshold, skip admin and go to PO after finance
    new_status = "finance_approved"
    with _conn() as c:
        c.execute(
            """UPDATE requisitions SET status=?, finance_approved_by=?, finance_approved_at=?, updated_at=? WHERE id=?""",
            (new_status, user["username"], now, now, req_id),
        )
        c.commit()
    audit.log_event(user, "procurement.approve_finance", f"requisition:{req_id}", "success",
                    detail={"needs_admin": bool(req["needs_admin"]), "total_usd": req["total_usd"]})
    req = get_requisition(req_id)
    if not req["needs_admin"]:
        return issue_po(user, req_id, auto=True)
    return req


def approve_admin(user: dict, req_id: str) -> dict:
    from .permissions_ext import can
    if not can(user, "procurement.approve_admin"):
        raise PermissionError("lacks procurement.approve_admin")
    req = get_requisition(req_id)
    _deny_self_approve(user, req)
    _deny_multi_level_approve(user, req)
    if req["status"] != "finance_approved":
        raise ValueError("expected status finance_approved")
    if not req["needs_admin"]:
        raise ValueError("admin approval not required for this amount")
    now = _now()
    with _conn() as c:
        c.execute(
            """UPDATE requisitions SET status='admin_approved', admin_approved_by=?, admin_approved_at=?, updated_at=? WHERE id=?""",
            (user["username"], now, now, req_id),
        )
        c.commit()
    audit.log_event(user, "procurement.approve_admin", f"requisition:{req_id}", "success")
    return issue_po(user, req_id, auto=True)


def reject(user: dict, req_id: str, reason: str) -> dict:
    from .permissions_ext import can
    if not (can(user, "procurement.approve_dept") or can(user, "procurement.approve_finance")
            or can(user, "procurement.approve_admin")):
        raise PermissionError("cannot reject")
    req = get_requisition(req_id)
    _deny_self_approve(user, req)
    _deny_multi_level_approve(user, req)
    if req["status"] not in ("submitted", "dept_approved", "finance_approved"):
        raise ValueError("cannot reject in current status")
    reason = (reason or "").strip() or "No reason given"
    now = _now()
    with _conn() as c:
        c.execute(
            """UPDATE requisitions SET status='rejected', rejection_reason=?, updated_at=? WHERE id=?""",
            (reason, now, req_id),
        )
        c.commit()
    audit.log_event(user, "procurement.reject", f"requisition:{req_id}", "success",
                    detail={"reason": reason[:200], "from_status": req["status"]})
    return get_requisition(req_id)


def issue_po(user: dict, req_id: str, auto: bool = False) -> dict:
    """Generate PO after required approvals. Printable only — no supplier transmit."""
    req = get_requisition(req_id)
    if req["needs_admin"]:
        if req["status"] != "admin_approved":
            raise ValueError("admin approval required before PO")
    else:
        if req["status"] not in ("finance_approved", "admin_approved"):
            raise ValueError("finance approval required before PO")
    supplier_id = req["lines"][0]["supplier_id"]
    po = "PO-" + datetime.now(timezone.utc).strftime("%Y%m") + "-" + uuid.uuid4().hex[:6].upper()
    now = _now()
    with _conn() as c:
        existing = c.execute("SELECT po_number FROM purchase_orders WHERE requisition_id=?", (req_id,)).fetchone()
        if existing:
            return get_po(existing["po_number"])
        c.execute(
            """INSERT INTO purchase_orders
               (po_number, requisition_id, supplier_id, department_id, status, total_usd, issued_at, issued_by, notes)
               VALUES (?,?,?,?, 'issued', ?, ?, ?, ?)""",
            (po, req_id, supplier_id, req["department_id"], req["total_usd"], now, user["username"],
             "SYNTHETIC PO — export/printable only; supplier integration NOT WIRED"),
        )
        for ln in req["lines"]:
            c.execute(
                "INSERT INTO po_lines VALUES (?,?,?,?,?,?,?,0)",
                ("PL-" + uuid.uuid4().hex[:8].upper(), po, ln["sku"], ln["description"],
                 ln["qty"], ln["unit_price"], ln["line_total"]),
            )
        c.execute("UPDATE requisitions SET status='po_issued', updated_at=? WHERE id=?", (now, req_id))
        c.commit()
    audit.log_event(user, "procurement.issue_po", f"po:{po}", "success",
                    detail={"requisition_id": req_id, "auto": auto, "integration_stub": "supplier_email_edi_punchout"})
    return get_po(po)


def receive_po(user: dict, po_number: str, receipts: list[dict], note: str = "") -> dict:
    """receipts: [{line_id or sku, qty}]"""
    from .permissions_ext import can
    if not can(user, "procurement.receive"):
        raise PermissionError("lacks procurement.receive")
    po = get_po(po_number)
    if po["status"] in ("closed",):
        raise ValueError("PO closed")
    now = _now()
    with _conn() as c:
        for r in receipts:
            qty = float(r.get("qty") or 0)
            if qty <= 0:
                continue
            if r.get("id"):
                c.execute("UPDATE po_lines SET qty_received = qty_received + ? WHERE id=? AND po_number=?",
                          (qty, r["id"], po_number))
            elif r.get("sku"):
                c.execute("UPDATE po_lines SET qty_received = qty_received + ? WHERE sku=? AND po_number=?",
                          (qty, r["sku"], po_number))
        lines = c.execute("SELECT qty, qty_received FROM po_lines WHERE po_number=?", (po_number,)).fetchall()
        all_done = all(float(l["qty_received"]) + 1e-9 >= float(l["qty"]) for l in lines)
        any_recv = any(float(l["qty_received"]) > 0 for l in lines)
        status = "received" if all_done else ("partially_received" if any_recv else po["status"])
        c.execute("UPDATE purchase_orders SET status=? WHERE po_number=?", (status, po_number))
        c.execute("INSERT INTO receipts VALUES (?,?,?,?,?,?)",
                  ("RCV-" + uuid.uuid4().hex[:8].upper(), po_number, user["username"], now,
                   json.dumps(receipts), note))
        req_status = "received" if all_done else "partially_received"
        if all_done:
            req_status = "closed"
            c.execute("UPDATE purchase_orders SET status='closed' WHERE po_number=?", (po_number,))
        c.execute("UPDATE requisitions SET status=?, updated_at=? WHERE id=?",
                  (req_status if not all_done else "closed", now, po["requisition_id"]))
        c.commit()
    audit.log_event(user, "procurement.receive", f"po:{po_number}", "success",
                    detail={"note": note[:100]})
    return get_po(po_number)


def get_requisition(req_id: str) -> dict:
    init_db()
    with _conn() as c:
        r = c.execute("SELECT * FROM requisitions WHERE id=?", (req_id,)).fetchone()
        if not r:
            raise KeyError(req_id)
        req = dict(r)
        req["lines"] = [dict(x) for x in c.execute(
            "SELECT * FROM req_lines WHERE requisition_id=? ORDER BY id", (req_id,)).fetchall()]
        req["needs_admin"] = bool(req["needs_admin"])
        po = c.execute("SELECT po_number FROM purchase_orders WHERE requisition_id=?", (req_id,)).fetchone()
        req["po_number"] = po["po_number"] if po else None
    return req


def get_po(po_number: str) -> dict:
    init_db()
    with _conn() as c:
        r = c.execute("SELECT * FROM purchase_orders WHERE po_number=?", (po_number,)).fetchone()
        if not r:
            raise KeyError(po_number)
        po = dict(r)
        po["lines"] = [dict(x) for x in c.execute(
            "SELECT * FROM po_lines WHERE po_number=? ORDER BY id", (po_number,)).fetchall()]
        sup = c.execute("SELECT * FROM suppliers WHERE id=?", (po["supplier_id"],)).fetchone()
        po["supplier"] = dict(sup) if sup else {"id": po["supplier_id"], "name": po["supplier_id"]}
    po["integration_stub"] = {
        "name": "supplier_email_edi_punchout",
        "wired": False,
        "note": "STUB — not connected to Sysco/Medline/etc. Export/print only.",
    }
    return po


def list_requisitions(user: dict | None = None, status: str | None = None, department_id: str | None = None) -> list[dict]:
    init_db()
    with _conn() as c:
        q = "SELECT * FROM requisitions WHERE 1=1"
        args: list[Any] = []
        if status:
            q += " AND status=?"; args.append(status)
        if department_id:
            q += " AND department_id=?"; args.append(department_id)
        q += " ORDER BY updated_at DESC"
        rows = [dict(r) for r in c.execute(q, args).fetchall()]
    if user and user.get("role") == "requester":
        rows = [r for r in rows if r["requester"] == user["username"]]
    elif user and user.get("role") == "dept_head" and user.get("department"):
        rows = [r for r in rows if r["department_id"] == user["department"]]
    for r in rows:
        r["needs_admin"] = bool(r["needs_admin"])
    return rows


def approval_queue(user: dict) -> list[dict]:
    from .permissions_ext import can
    init_db()
    out = []
    if can(user, "procurement.approve_dept"):
        rows = list_requisitions(status="submitted")
        if user.get("role") == "dept_head" and user.get("department"):
            rows = [r for r in rows if r["department_id"] == user["department"]]
        for r in rows:
            if r["requester"] != user.get("username"):
                r = dict(r); r["queue"] = "dept"; out.append(r)
    if can(user, "procurement.approve_finance"):
        for r in list_requisitions(status="dept_approved"):
            if r["requester"] != user.get("username"):
                r = dict(r); r["queue"] = "finance"; out.append(r)
    if can(user, "procurement.approve_admin"):
        for r in list_requisitions(status="finance_approved"):
            if r.get("needs_admin") and r["requester"] != user.get("username"):
                r = dict(r); r["queue"] = "admin"; out.append(r)
    return out


def list_pos(status: str | None = None) -> list[dict]:
    init_db()
    with _conn() as c:
        q = "SELECT * FROM purchase_orders"
        args: list[Any] = []
        if status:
            q += " WHERE status=?"; args.append(status)
        q += " ORDER BY issued_at DESC"
        return [dict(r) for r in c.execute(q, args).fetchall()]


def dashboard() -> dict:
    init_db()
    budgets = [budget_for(d["id"]) for d in DEPARTMENTS]
    open_pos = [p for p in list_pos() if p["status"] in ("issued", "partially_received")]
    with _conn() as c:
        by_sup = [dict(r) for r in c.execute(
            """SELECT supplier_id, COUNT(*) n, SUM(total_usd) spend
               FROM purchase_orders GROUP BY supplier_id ORDER BY spend DESC"""
        ).fetchall()]
        pending = c.execute(
            """SELECT status, COUNT(*) n FROM requisitions
               WHERE status IN ('submitted','dept_approved','finance_approved')
               GROUP BY status"""
        ).fetchall()
    return {
        "budgets": budgets,
        "open_pos": open_pos,
        "supplier_spend": by_sup,
        "pending_counts": {r["status"]: r["n"] for r in pending},
        "admin_threshold_usd": ADMIN_APPROVAL_THRESHOLD,
        "catalog_disclaimer": "All catalog prices are EXAMPLE only — not real supplier quotes.",
        "integration_stub": "supplier_email_edi_punchout (NOT WIRED)",
    }


def finance_procurement_summary() -> dict:
    """Snippet for finance tab."""
    d = dashboard()
    committed = sum(b["spent_usd"] for b in d["budgets"])
    budget = sum(b["budget_usd"] for b in d["budgets"])
    return {
        "month_committed_usd": committed,
        "month_budget_usd": budget,
        "open_po_count": len(d["open_pos"]),
        "open_po_usd": sum(p["total_usd"] for p in d["open_pos"]),
        "pending_approvals": d["pending_counts"],
        "supplier_spend": d["supplier_spend"][:5],
        "disclaimer": "SYNTHETIC procurement ledger — not AP/GL posted.",
    }


# Integration stub (intentionally not implemented)
def transmit_po_to_supplier(po_number: str, method: str = "email_edi_punchout") -> dict:
    """STUB: would send PO via supplier email / EDI / punchout (e.g. Sysco). NOT WIRED."""
    raise NotImplementedError(
        f"STUB supplier_email_edi_punchout — PO {po_number} not transmitted "
        f"(method={method}). Export/print only in this demo."
    )
