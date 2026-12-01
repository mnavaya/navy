"""Extra permission keys for modules/ — extends scripts.access_control without editing it."""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scripts import access_control as ac  # noqa: E402

# New roles used by procurement (existing roles unchanged)
EXT_ROLES = ("requester", "dept_head", "finance_approver", "security", "acc_manager")

EXT_PERMISSIONS = {
    "capacity.read":        {"ops_manager", "analyst", "cfo"},
    "capacity.simulate":    {"ops_manager", "analyst"},
    "discharge.read":       {"ops_manager", "analyst"},
    "denials.read":         {"cfo", "analyst"},
    "price_transparency.read": {"cfo", "analyst", "admin"},
    "workforce.read":       {"ops_manager", "analyst"},
    "workforce.flags.read": {"ops_manager"},
    "audit.write":          {"admin", "cfo", "ops_manager", "analyst", "requester", "dept_head", "finance_approver", "security"},
    "audit.read":           {"admin"},
    "audit.verify":         {"admin"},
    "interop.export":       {"ops_manager", "analyst"},
    "sustainability.read":  {"admin", "cfo", "ops_manager", "analyst", "finance_approver"},
    "quality.read":         {"ops_manager", "analyst", "cfo"},
    # Adult Care Center — no access for unrelated requester/analyst roles
    "acc.view": {"admin", "acc_manager", "ops_manager", "cfo", "finance_approver", "security"},
    "acc.manage": {"admin", "acc_manager", "ops_manager"},
    "acc.billing": {"admin", "acc_manager", "cfo", "finance_approver"},
    "acc.family": {"admin", "acc_manager"},
    "acc.incidents": {"admin", "acc_manager", "ops_manager", "security"},
    # Research & Innovation: everyone may read and contribute; managing status/scores is leadership
    "research.view": {"admin", "cfo", "ops_manager", "analyst", "requester", "dept_head", "finance_approver", "security", "acc_manager"},
    "research.contribute": {"admin", "cfo", "ops_manager", "analyst", "requester", "dept_head", "finance_approver", "security", "acc_manager"},
    "research.manage": {"admin", "cfo", "ops_manager"},
    # Procurement
    "procurement.read":           {"admin", "cfo", "ops_manager", "analyst", "requester", "dept_head", "finance_approver"},
    "procurement.request":        {"requester", "dept_head", "admin"},
    "procurement.approve_dept":   {"dept_head", "admin"},
    "procurement.approve_finance": {"cfo", "finance_approver", "admin"},
    "procurement.approve_admin":  {"admin"},
    "procurement.receive":        {"requester", "dept_head", "ops_manager", "admin"},
    "procurement.dashboard":      {"admin", "cfo", "finance_approver", "dept_head", "ops_manager", "analyst"},
    "procurement.manage_catalog": {"admin"},
    # Security & Safety
    "security.raise":        {"admin", "cfo", "ops_manager", "analyst", "requester", "dept_head", "finance_approver", "security"},
    "security.board":        {"admin", "ops_manager", "security"},
    "security.respond":      {"admin", "ops_manager", "security"},
    "security.resolve":      {"admin", "ops_manager", "security"},
    "security.cctv.view":    {"admin", "security"},
    "security.cctv.manage":  {"admin"},
    # Badge Access
    "badges.view":        {"admin", "security", "ops_manager"},
    "badges.manage":      {"admin", "security"},
    "badges.simulate":    {"admin", "security"},
    "places.manage":      {"admin", "security"},
    "access_log.view":    {"admin", "security", "ops_manager"},
}



def all_roles() -> tuple:
    return tuple(dict.fromkeys(tuple(ac.ROLES) + EXT_ROLES))


def all_permissions() -> dict:
    out = {k: set(v) for k, v in ac.PERMISSIONS.items()}
    out.update({k: set(v) for k, v in EXT_PERMISSIONS.items()})
    return out


def can(user, perm: str) -> bool:
    return bool(user) and user.get("role") in all_permissions().get(perm, set())


def require(user, perm: str) -> None:
    if not can(user, perm):
        raise PermissionError(f"{(user or {}).get('username','anonymous')} lacks {perm}")


def authenticate_ext(username: str, pw: str) -> dict | None:
    """authenticate() + department / display_name from users.json."""
    u = ac.authenticate(username, pw)
    if not u:
        return None
    rec = ac.load_users().get(username) or {}
    u["department"] = rec.get("department")
    u["display_name"] = rec.get("display_name")
    return u
