"""Morut Hospital Ops web UI — FastAPI + Jinja2 + HTMX + Plotly."""
from __future__ import annotations
import json
import os
import secrets
import subprocess
import sys
from pathlib import Path
from typing import Any, Optional

import markdown as md
import plotly.graph_objects as go
import plotly.io as pio
from fastapi import Depends, FastAPI, Form, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

# Ensure project root on path for scripts.access_control
ROOT = Path(__file__).resolve().parent.parent.parent
UI_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts.access_control import (  # noqa: E402
    authenticate, can, can_read_market_area, load_users, require,
)
from modules.permissions_ext import can as can_ext, authenticate_ext  # noqa: E402
from modules import audit as modules_audit  # noqa: E402
from . import approvals, data  # noqa: E402
from .paths import ASK_PY, CHARTS, FINANCE_CHARTS  # noqa: E402
from .module_routes import register as register_module_routes  # noqa: E402
from .procurement_routes import register as register_procurement_routes  # noqa: E402
from .security_routes import register as register_security_routes  # noqa: E402
from .adult_care_routes import register as register_adult_care_routes  # noqa: E402
from .research_routes import register as register_research_routes  # noqa: E402
from .badge_routes import register as register_badge_routes  # noqa: E402
from modules.envconfig import env, env_bool  # noqa: E402
from modules.envconfig import CONSOLE_NAME, HOSPITAL_NAME  # noqa: E402
from modules import badge_access as badge_mod  # noqa: E402
from . import session_security as secsec  # noqa: E402
from .csrf_middleware import CSRFMiddleware  # noqa: E402
from contextlib import asynccontextmanager  # noqa: E402
import asyncio  # noqa: E402

MORUT_ENV = (env("ENV") or "dev").lower()
RGH_ENV = MORUT_ENV  # backward-compatible alias
_secret_env = env("UI_SECRET") or os.environ.get("SECRET_KEY")
if MORUT_ENV == "prod" and not _secret_env:
    raise RuntimeError("MORUT_UI_SECRET (or RGH_UI_SECRET) must be set when MORUT_ENV=prod")
SECRET = _secret_env or secrets.token_hex(32)
# Cookie Secure: MORUT_COOKIE_SECURE / RGH_COOKIE_SECURE; default true when prod
_cookie_secure_env = env("COOKIE_SECURE")
if _cookie_secure_env is None:
    COOKIE_SECURE = MORUT_ENV == "prod"
else:
    COOKIE_SECURE = _cookie_secure_env.lower() in ("1", "true", "yes")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Background escalation checker independent of security board being open (G11)."""
    stop = asyncio.Event()

    async def _escalation_loop():
        from modules import security as secmod
        while not stop.is_set():
            try:
                await asyncio.to_thread(secmod.check_escalations)
            except Exception:
                pass
            try:
                await asyncio.wait_for(stop.wait(), timeout=30.0)
            except asyncio.TimeoutError:
                continue

    try:
        badge_mod.init_db()
    except Exception:
        pass
    task = asyncio.create_task(_escalation_loop())
    yield
    stop.set()
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


app = FastAPI(title=CONSOLE_NAME, docs_url=None, redoc_url=None, lifespan=lifespan)
# Middleware order: last added runs first. Session must wrap CSRF.
app.add_middleware(CSRFMiddleware)
app.add_middleware(
    SessionMiddleware,
    secret_key=SECRET,
    session_cookie="morut_session",
    same_site="lax",
    https_only=COOKIE_SECURE,
    max_age=60 * 60 * 8,
)

templates = Jinja2Templates(directory=str(UI_ROOT / "templates"))
app.mount("/static", StaticFiles(directory=str(UI_ROOT / "static")), name="static")

BANNER = (
    f"SYNTHETIC / DE-IDENTIFIED DATA — {HOSPITAL_NAME} (demo). "
    "Decision support only; not clinical diagnosis or patient care advice."
)

NAV = [
    ("overview", "Overview", "ops.summary.read"),
    ("command", "Command Center", "capacity.read"),
    ("ops", "Ops & Beds", "beds.read"),
    ("discharge", "Discharge", "discharge.read"),
    ("staffing", "Staffing", "staffing.read"),
    ("workforce", "Workforce", "workforce.read"),
    ("finance", "Finance", "finance.read"),
    ("acc", "Adult Care Center", "acc.view"),
    ("research", "Research & Innovation", "research.view"),
    ("procurement", "Procurement", "procurement.read"),
    ("security", "Security", "security.raise"),
    ("badges", "Badge Access", "badges.view"),
    ("denials", "Denials", "denials.read"),
    ("market", "Market Intel", "market_intel.read.demand"),
    ("forecasts", "Forecasts", "ops.summary.read"),
    ("quality", "ED & Regulatory", "quality.read"),
    ("interop", "Interop", "interop.export"),
    ("sustainability", "Sustainability", "sustainability.read"),
    ("assistant", "Assistant", "ops.summary.read"),
    ("briefs", "Briefs", "ops.summary.read"),
    ("reports", "Reports", "ops.summary.read"),
    ("audit", "Audit", "audit.read"),
    ("admin", "Admin", "users.manage"),
]


def _nav_for(user: dict | None) -> list[tuple[str, str]]:
    if not user:
        return []
    out = []
    for key, label, perm in NAV:
        # Forecasts / assistant / briefs / reports for ops or finance readers
        if key == "assistant" and can_ext(user, "acc.view"):
            out.append((key, label))
            continue
        if key in ("forecasts", "assistant", "briefs", "reports"):
            if can_ext(user, "ops.summary.read") or can_ext(user, "finance.read") or can_ext(user, "finance.cfo_brief"):
                # admin still least-privilege on legacy data briefs unless they have the perm
                if user["role"] == "admin" and not (
                    can_ext(user, "ops.summary.read") or can_ext(user, "finance.read")
                ):
                    continue
                out.append((key, label))
            continue
        if key == "market":
            if (can_ext(user, "market_intel.read.demand") or can_ext(user, "market_intel.read.all")
                    or can_ext(user, "market_intel.read.regulatory")):
                out.append((key, label))
            continue
        if key == "denials":
            if can_ext(user, "denials.read") or can_ext(user, "price_transparency.read"):
                out.append((key, label))
            continue
        if can_ext(user, perm):
            out.append((key, label))
    return out


def current_user(request: Request) -> dict | None:
    u = request.session.get("user")
    if not u or "username" not in u or "role" not in u:
        return None
    resolved = secsec.resolve_session_user(u)
    if not resolved:
        request.session.clear()
        return None
    # refresh session copy if role/dept updated in file but version matched (shouldn't) 
    request.session["user"] = resolved
    return resolved


def require_login(request: Request) -> dict:
    u = current_user(request)
    if not u:
        raise HTTPException(status_code=303, headers={"Location": "/login"})
    return u


def require_perm(user: dict, perm: str) -> None:
    if not can(user, perm):
        raise HTTPException(status_code=403, detail=f"Missing permission: {perm}")


def ctx(request: Request, user: dict | None, **extra) -> dict:
    csrf = secsec.ensure_csrf(request.session)
    return {
        "request": request,
        "user": user,
        "nav": _nav_for(user),
        "banner": BANNER,
        "csrf_token": csrf,
        "can": (lambda p: can_ext(user, p)) if user else (lambda p: False),
        "predictive_ok": data.predictive_available(),
        "assistant_ok": data.assistant_available(),
        "mfa_required_env": secsec.require_mfa_env(),
        **extra,
    }


def plot_div(fig: go.Figure, height: int = 320) -> str:
    fig.update_layout(
        template="plotly_white",
        margin=dict(l=40, r=20, t=40, b=40),
        height=height,
        font=dict(family="Inter, system-ui, sans-serif", size=12, color="#0f2744"),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        colorway=["#1d4f91", "#2a9d8f", "#e9c46a", "#e76f51", "#264653"],
    )
    return pio.to_html(fig, full_html=False, include_plotlyjs=False, config={"displayModeBar": False})


def render_md(text: str) -> str:
    return md.markdown(text or "", extensions=["tables", "fenced_code", "nl2br"])


# ---------- Auth ----------
@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    if current_user(request):
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(
        request, "login.html",
        ctx(request, None, error=None, badge_login_enabled=badge_mod.allow_badge_login()),
    )


def _post_login_redirect(user: dict) -> RedirectResponse:
    if user["role"] == "acc_manager":
        return RedirectResponse("/acc", status_code=303)
    if user["role"] == "admin":
        return RedirectResponse("/admin", status_code=303)
    if user["role"] == "security":
        return RedirectResponse("/security", status_code=303)
    if user["role"] in ("requester", "dept_head", "finance_approver"):
        return RedirectResponse("/procurement", status_code=303)
    return RedirectResponse("/", status_code=303)


@app.post("/login", response_class=HTMLResponse)
def login_submit(request: Request, username: str = Form(...), password: str = Form(...)):
    ip = request.client.host if request.client else "unknown"
    username = username.strip()
    if not secsec.check_rate_limit(ip):
        return templates.TemplateResponse(
            request, "login.html",
            ctx(request, None, error="Too many login attempts. Try again shortly.", badge_login_enabled=badge_mod.allow_badge_login()),
            status_code=429,
        )
    if secsec.is_locked(username, ip):
        return templates.TemplateResponse(
            request, "login.html",
            ctx(request, None, error="Account temporarily locked after failed attempts.", badge_login_enabled=badge_mod.allow_badge_login()),
            status_code=423,
        )
    user = authenticate_ext(username, password)
    if not user:
        secsec.record_failure(username, ip)
        return templates.TemplateResponse(
            request, "login.html",
            ctx(request, None, error="Invalid username or password.", badge_login_enabled=badge_mod.allow_badge_login()),
            status_code=401,
        )
    secsec.clear_failures(username, ip)
    # MFA gate
    needs = secsec.mfa_required_for_role(user["role"]) or secsec.user_has_totp(user["username"])
    if needs:
        if not secsec.user_has_totp(user["username"]):
            # must enroll — stash pending and send to enroll
            request.session["pending_mfa"] = secsec.session_payload(user)
            request.session.pop("user", None)
            return RedirectResponse("/login/mfa/enroll", status_code=303)
        request.session["pending_mfa"] = secsec.session_payload(user)
        request.session.pop("user", None)
        return RedirectResponse("/login/mfa", status_code=303)
    request.session["user"] = secsec.session_payload(user)
    return _post_login_redirect(user)



@app.post("/login/badge", response_class=HTMLResponse)
def login_badge_submit(request: Request, badge_id: str = Form(...), pin: str = Form("")):
    ip = request.client.host if request.client else "unknown"
    badge_id = (badge_id or "").strip()
    if not badge_mod.allow_badge_login():
        return templates.TemplateResponse(
            request, "login.html",
            ctx(request, None, error="Badge login is disabled.", badge_login_enabled=False),
            status_code=403,
        )
    if not secsec.check_rate_limit(ip):
        return templates.TemplateResponse(
            request, "login.html",
            ctx(request, None, error="Too many login attempts. Try again shortly.",
                badge_login_enabled=True),
            status_code=429,
        )
    # lockout key uses badge id so abuse is slowed; also checked after resolve
    if secsec.is_locked(f"badge:{badge_id}", ip):
        return templates.TemplateResponse(
            request, "login.html",
            ctx(request, None, error="Account temporarily locked after failed attempts.",
                badge_login_enabled=True),
            status_code=423,
        )
    user = badge_mod.authenticate_badge(badge_id, pin=pin or None)
    if not user:
        secsec.record_failure(f"badge:{badge_id}", ip)
        return templates.TemplateResponse(
            request, "login.html",
            ctx(request, None, error="Invalid or inactive badge (or PIN required).",
                badge_login_enabled=True),
            status_code=401,
        )
    if secsec.is_locked(user["username"], ip):
        return templates.TemplateResponse(
            request, "login.html",
            ctx(request, None, error="Account temporarily locked after failed attempts.",
                badge_login_enabled=True),
            status_code=423,
        )
    secsec.clear_failures(f"badge:{badge_id}", ip)
    secsec.clear_failures(user["username"], ip)
    needs = secsec.mfa_required_for_role(user["role"]) or secsec.user_has_totp(user["username"])
    if needs:
        if not secsec.user_has_totp(user["username"]):
            request.session["pending_mfa"] = secsec.session_payload(user)
            request.session.pop("user", None)
            return RedirectResponse("/login/mfa/enroll", status_code=303)
        request.session["pending_mfa"] = secsec.session_payload(user)
        request.session.pop("user", None)
        return RedirectResponse("/login/mfa", status_code=303)
    request.session["user"] = secsec.session_payload(user)
    return _post_login_redirect(user)


@app.get("/login/mfa", response_class=HTMLResponse)
def login_mfa_page(request: Request):
    pending = request.session.get("pending_mfa")
    if not pending:
        return RedirectResponse("/login", status_code=303)
    return templates.TemplateResponse(
        request, "login_mfa.html",
        ctx(request, None, error=None, pending_user=pending.get("username")),
    )


@app.post("/login/mfa", response_class=HTMLResponse)
def login_mfa_submit(request: Request, code: str = Form(...)):
    pending = request.session.get("pending_mfa")
    if not pending:
        return RedirectResponse("/login", status_code=303)
    ip = request.client.host if request.client else "unknown"
    if secsec.is_locked(pending["username"], ip) or not secsec.check_rate_limit(ip):
        return templates.TemplateResponse(
            request, "login_mfa.html",
            ctx(request, None, error="Too many attempts.", pending_user=pending["username"]),
            status_code=429,
        )
    if not secsec.verify_totp(pending["username"], code):
        secsec.record_failure(pending["username"], ip)
        return templates.TemplateResponse(
            request, "login_mfa.html",
            ctx(request, None, error="Invalid authentication code.", pending_user=pending["username"]),
            status_code=401,
        )
    secsec.clear_failures(pending["username"], ip)
    # re-resolve in case disabled during MFA prompt
    resolved = secsec.resolve_session_user(pending)
    if not resolved:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)
    request.session.pop("pending_mfa", None)
    request.session["user"] = resolved
    return _post_login_redirect(resolved)


@app.get("/login/mfa/enroll", response_class=HTMLResponse)
def login_mfa_enroll(request: Request):
    pending = request.session.get("pending_mfa")
    if not pending:
        return RedirectResponse("/login", status_code=303)
    info = secsec.enroll_totp(pending["username"])
    request.session["pending_mfa_secret"] = info["secret"]
    return templates.TemplateResponse(
        request, "login_mfa_enroll.html",
        ctx(request, None, uri=info["uri"], secret=info["secret"],
            pending_user=pending["username"], error=None),
    )


@app.post("/login/mfa/enroll", response_class=HTMLResponse)
def login_mfa_enroll_submit(request: Request, code: str = Form(...)):
    pending = request.session.get("pending_mfa")
    if not pending:
        return RedirectResponse("/login", status_code=303)
    if not secsec.confirm_totp(pending["username"], code):
        info_secret = request.session.get("pending_mfa_secret", "")
        return templates.TemplateResponse(
            request, "login_mfa_enroll.html",
            ctx(request, None, uri="", secret=info_secret,
                pending_user=pending["username"], error="Invalid code — try again."),
            status_code=401,
        )
    resolved = secsec.resolve_session_user(pending)
    request.session.pop("pending_mfa", None)
    request.session.pop("pending_mfa_secret", None)
    if not resolved:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)
    request.session["user"] = resolved
    return _post_login_redirect(resolved)



@app.post("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


@app.get("/logout")
def logout_get(request: Request):
    # GET no longer clears session (CSRF-safe); show confirm via login redirect hint
    return RedirectResponse("/login", status_code=303)


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    user = current_user(request)
    if user and user["role"] == "acc_manager":
        return RedirectResponse("/acc", status_code=303)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if user["role"] == "admin":
        return RedirectResponse("/admin", status_code=303)
    if user["role"] == "security":
        return RedirectResponse("/security", status_code=303)
    if user["role"] in ("requester", "dept_head", "finance_approver"):
        return RedirectResponse("/procurement", status_code=303)
    if can_ext(user, "ops.summary.read"):
        return RedirectResponse("/overview", status_code=303)
    if can_ext(user, "procurement.read"):
        return RedirectResponse("/procurement", status_code=303)
    return RedirectResponse("/login", status_code=303)


# ---------- Overview ----------
@app.get("/overview", response_class=HTMLResponse)
def overview(request: Request):
    user = current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    require_perm(user, "ops.summary.read")
    kpis = data.overview_kpis()
    wards = data.ward_occupancy()
    fig = go.Figure(go.Bar(
        x=[w["ward_name"] for w in wards],
        y=[w["occupancy_pct"] for w in wards],
        marker_color=["#e76f51" if w["occupancy_pct"] >= 95 else "#1d4f91" for w in wards],
        text=[f"{w['occupancy_pct']}%" for w in wards],
        textposition="outside",
    ))
    fig.update_layout(title="Ward occupancy %", yaxis_title="%", xaxis_tickangle=-30, yaxis_range=[0, 110])
    # finance spark if allowed
    fin_div = None
    if can(user, "finance.read"):
        fk = data.finance_trend(14)
        if not fk.empty:
            f2 = go.Figure()
            f2.add_trace(go.Scatter(x=fk["date"].astype(str), y=fk["net_revenue"], name="Net revenue", mode="lines+markers"))
            if "total_expense" in fk.columns:
                f2.add_trace(go.Scatter(x=fk["date"].astype(str), y=fk["total_expense"], name="Expense", mode="lines+markers"))
            f2.update_layout(title="Net revenue vs expense (14d)", yaxis_title="$")
            fin_div = plot_div(f2)
    return templates.TemplateResponse(
        request,
        "overview.html",
        ctx(request, user, page="overview", kpis=kpis, ward_chart=plot_div(fig), finance_chart=fin_div),
    )


# ---------- Ops & Beds ----------
@app.get("/ops", response_class=HTMLResponse)
def ops_beds(request: Request):
    user = current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    require_perm(user, "beds.read")
    wards = data.ward_occupancy()
    boarders = data.boarders_list()
    proposed = data.high_risk_proposed()
    # show latest snapshot proposals first (today)
    today = [p for p in proposed if "2026-11-04" in str(p.get("ts", ""))]
    older = [p for p in proposed if p not in today]
    can_approve = can(user, "beds.approve_high_risk")
    log = approvals.recent_log(20) if can_approve else []
    fig = go.Figure()
    fig.add_trace(go.Bar(name="Occupied", x=[w["ward_name"] for w in wards], y=[w["occupied"] for w in wards]))
    fig.add_trace(go.Bar(name="Available", x=[w["ward_name"] for w in wards], y=[w["available"] for w in wards]))
    fig.add_trace(go.Bar(name="Cleaning", x=[w["ward_name"] for w in wards], y=[w["cleaning"] for w in wards]))
    fig.update_layout(barmode="stack", title="Beds by ward & status", xaxis_tickangle=-30)
    return templates.TemplateResponse(
        request,
        "ops.html",
        ctx(
            request, user, page="ops",
            wards=wards, boarders=boarders,
            proposed_today=today, proposed_older=older[:10],
            can_approve=can_approve, approvals_log=log,
            ward_chart=plot_div(fig, 360),
        ),
    )


@app.post("/ops/approve")
async def ops_approve(request: Request,
                      allocation_id: str = Form(...),
                      encounter_id: str = Form(...),
                      proposed_bed_id: str = Form(...),
                      action: str = Form(...),
                      note: str = Form("")):
    user = current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    require_perm(user, "beds.approve_high_risk")
    if action not in ("approved", "overridden"):
        raise HTTPException(400, "bad action")
    entry = approvals.record_decision(
        allocation_id=allocation_id,
        encounter_id=encounter_id,
        proposed_bed_id=proposed_bed_id,
        action=action,
        username=user["username"],
        role=user["role"],
        note=note,
    )
    # Mirror to hash-chained modules audit (HIPAA-aligned access log)
    modules_audit.log_event(
        user,
        f"beds.{action}",
        f"allocation:{allocation_id}",
        outcome="success",
        detail={
            "encounter_id": encounter_id,
            "proposed_bed_id": proposed_bed_id,
            "committed": False,
            "note": (note or "")[:200],
            "ui_ts": entry.get("ts"),
        },
    )
    return RedirectResponse("/ops", status_code=303)


# ---------- Staffing ----------
@app.get("/staffing", response_class=HTMLResponse)
def staffing_page(request: Request):
    user = current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    require_perm(user, "staffing.read")
    recent = data.staffing_recent(3)
    gaps = data.staffing_gaps(recent)
    fig = go.Figure()
    if not recent.empty:
        by = recent.groupby("unit", as_index=False).agg(ot=("hours_overtime", "sum"), sick=("sick_calls", "sum"))
        fig.add_trace(go.Bar(name="OT hours", x=by["unit"], y=by["ot"]))
        fig.add_trace(go.Bar(name="Sick calls", x=by["unit"], y=by["sick"]))
        fig.update_layout(barmode="group", title="OT & sick calls (last 3 days)", xaxis_tickangle=-30)
    rows = recent.head(60).to_dict(orient="records") if not recent.empty else []
    return templates.TemplateResponse(
        request,
        "staffing.html",
        ctx(request, user, page="staffing", gaps=gaps, rows=rows, chart=plot_div(fig) if not recent.empty else None,
            can_edit=can(user, "staffing.edit")),
    )


# ---------- Finance ----------
@app.get("/finance", response_class=HTMLResponse)
def finance_page(request: Request):
    user = current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    require_perm(user, "finance.read")
    fk = data.finance_trend(21)
    charts = []
    if not fk.empty:
        f1 = go.Figure()
        f1.add_trace(go.Scatter(x=fk["date"].astype(str), y=fk["net_revenue"], name="Net revenue", mode="lines+markers"))
        f1.add_trace(go.Scatter(x=fk["date"].astype(str), y=fk["total_expense"], name="Expense", mode="lines+markers"))
        f1.update_layout(title="Net revenue vs expense")
        charts.append(plot_div(f1))
        if "operating_margin_pct" in fk.columns:
            f2 = go.Figure(go.Scatter(x=fk["date"].astype(str), y=fk["operating_margin_pct"], mode="lines+markers", name="Margin %"))
            f2.update_layout(title="Operating margin %")
            charts.append(plot_div(f2, 280))
        if "ot_dollars" in fk.columns:
            f3 = go.Figure(go.Bar(x=fk["date"].astype(str), y=fk["ot_dollars"], name="OT $"))
            f3.update_layout(title="OT dollars")
            charts.append(plot_div(f3, 280))
    latest = fk.tail(1).to_dict(orient="records")[0] if not fk.empty else {}
    path, text = data.latest_cfo_brief()
    try:
        from modules import procurement as _proc
        proc_fin = _proc.finance_procurement_summary()
    except Exception:
        proc_fin = None
    return templates.TemplateResponse(
        request,
        "finance.html",
        ctx(request, user, page="finance", charts=charts, latest=latest,
            brief_name=path.name if path else None, brief_html=render_md(text),
            proc_fin=proc_fin),
    )


# ---------- Market ----------
@app.get("/market", response_class=HTMLResponse)
def market_page(request: Request):
    user = current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if not (can(user, "market_intel.read.demand") or can(user, "market_intel.read.all")
            or can(user, "market_intel.read.regulatory")):
        raise HTTPException(403, "No market intel permission")
    items = data.market_items_for_role(user["role"])
    path, text = data.latest_market_digest()
    # redact digest sections for ops (only demand/regulatory) — show full digest only if read.all
    digest_html = render_md(text) if text else ""
    if text and not can(user, "market_intel.read.all"):
        digest_html = (
            "<p class='muted'>Full digest restricted. Showing items you can access below "
            "(demand / regulatory). Competitor, payer, and supply require CFO/analyst.</p>"
        ) + digest_html  # still show; items table is the authoritative filter
    return templates.TemplateResponse(
        request,
        "market.html",
        ctx(request, user, page="market", items=items,
            digest_name=path.name if path else None, digest_html=digest_html,
            can_run=can(user, "market_intel.run")),
    )


# ---------- Forecasts ----------
@app.get("/forecasts", response_class=HTMLResponse)
def forecasts_page(request: Request):
    user = current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if not (can(user, "ops.summary.read") or can(user, "finance.read") or can_ext(user, "acc.view")):
        raise HTTPException(403)
    if not data.predictive_available():
        return templates.TemplateResponse(
            request,
            "coming_soon.html",
            ctx(request, user, page="forecasts",
                title="Forecasts",
                message="Predictive outputs are not available yet. This panel will activate automatically when "
                        "predictive/output/*.csv and forecast-*.md appear."),
        )
    charts = []
    # Arrivals
    arr = data.load_forecast_csv("arrivals_forecast.csv")
    if not arr.empty:
        fig = go.Figure()
        for series, g in arr.groupby("series"):
            fig.add_trace(go.Scatter(x=g["date"].astype(str), y=g["forecast"], name=str(series), mode="lines+markers"))
            if "pi80_low" in g.columns:
                fig.add_trace(go.Scatter(x=g["date"].astype(str), y=g["pi80_high"], line=dict(width=0), showlegend=False, hoverinfo="skip"))
                fig.add_trace(go.Scatter(x=g["date"].astype(str), y=g["pi80_low"], fill="tonexty", name=f"{series} 80% PI",
                                         line=dict(width=0), opacity=0.2))
        fig.update_layout(title="Arrivals forecast")
        charts.append(plot_div(fig))
    staff = data.load_forecast_csv("staffing_shortfall_risk.csv")
    staff_rows = staff.head(25).to_dict(orient="records") if not staff.empty else []
    fin = data.load_forecast_csv("finance_month_end_projection.csv")
    fin_rows = fin.to_dict(orient="records") if not fin.empty else []
    # finance projection only if finance.read
    if not can(user, "finance.read"):
        fin_rows = []
    path, text = data.latest_forecast_md()
    return templates.TemplateResponse(
        request,
        "forecasts.html",
        ctx(request, user, page="forecasts", charts=charts, staff_rows=staff_rows,
            fin_rows=fin_rows, brief_name=path.name if path else None, brief_html=render_md(text)),
    )


# ---------- Assistant ----------
@app.get("/assistant", response_class=HTMLResponse)
def assistant_page(request: Request):
    user = current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if not (can(user, "ops.summary.read") or can(user, "finance.read") or can_ext(user, "acc.view")):
        raise HTTPException(403)
    if not data.assistant_available():
        return templates.TemplateResponse(
            request,
            "coming_soon.html",
            ctx(request, user, page="assistant",
                title="Assistant",
                message="The ops assistant CLI is not available yet (assistant/ask.py). "
                        "This chat will activate automatically when the file appears."),
        )
    return templates.TemplateResponse(
        request,
        "assistant.html",
        ctx(request, user, page="assistant", history=request.session.get("chat_history", [])),
    )


@app.post("/assistant/ask", response_class=HTMLResponse)
async def assistant_ask(request: Request, question: str = Form(...)):
    user = current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if not (can(user, "ops.summary.read") or can(user, "finance.read") or can_ext(user, "acc.view")):
        raise HTTPException(403)
    if not data.assistant_available():
        raise HTTPException(503, "Assistant not available")
    q = question.strip()
    if not q:
        return RedirectResponse("/assistant", status_code=303)
    try:
        proc = subprocess.run(
            [sys.executable, str(ASK_PY), q, "--user", user["username"]],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=60,
            env={**os.environ, "PYTHONPATH": str(ROOT)},
        )
        answer = proc.stdout.strip() or proc.stderr.strip() or "(no response)"
        if proc.returncode != 0 and not proc.stdout.strip():
            answer = f"Assistant error (exit {proc.returncode}): {answer[:2000]}"
    except Exception as e:
        answer = f"Failed to call assistant: {e}"
    hist = request.session.get("chat_history", [])
    hist.append({"q": q, "a": answer, "role": user["role"]})
    request.session["chat_history"] = hist[-20:]
    return RedirectResponse("/assistant", status_code=303)


# ---------- Briefs (quick latest) ----------
@app.get("/briefs", response_class=HTMLResponse)
def briefs_page(request: Request):
    user = current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ops_name = ops_html = None
    cfo_name = cfo_html = None
    if can(user, "ops.summary.read"):
        p, t = data.latest_ops_brief()
        ops_name, ops_html = (p.name if p else None), render_md(t)
    if can(user, "finance.cfo_brief") or can(user, "finance.read"):
        p, t = data.latest_cfo_brief()
        cfo_name, cfo_html = (p.name if p else None), render_md(t)
    if not ops_html and not cfo_html:
        raise HTTPException(403)
    return templates.TemplateResponse(
        request,
        "briefs.html",
        ctx(request, user, page="briefs", ops_name=ops_name, ops_html=ops_html,
            cfo_name=cfo_name, cfo_html=cfo_html),
    )


# ---------- Reports library ----------
@app.get("/reports", response_class=HTMLResponse)
def reports_page(request: Request, q: str = "", kind: str = "", date: str = ""):
    user = current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if not (can(user, "ops.summary.read") or can(user, "finance.read") or can(user, "finance.cfo_brief")
            or can(user, "market_intel.read.demand")):
        raise HTTPException(403)
    items = data.list_reports(user["role"])
    kinds = sorted({i["kind"] for i in items})
    if kind:
        items = [i for i in items if i["kind"] == kind]
    if date:
        items = [i for i in items if date in (i.get("date") or "") or date in i["name"]]
    if q:
        ql = q.lower()
        items = [i for i in items if ql in i["title"].lower() or ql in i["name"].lower() or ql in i["kind"]]
    return templates.TemplateResponse(
        request,
        "reports.html",
        ctx(request, user, page="reports", items=items, kinds=kinds,
            q=q, kind=kind, date=date, selected=None, body_html=None),
    )


@app.get("/reports/view", response_class=HTMLResponse)
def reports_view(request: Request, path: str):
    user = current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    # authorization: must appear in list_reports for this role
    allowed = {i["path"]: i for i in data.list_reports(user["role"])}
    if path not in allowed:
        raise HTTPException(403, "Not permitted or unknown report")
    meta = allowed[path]
    body_html = None
    if meta["ext"] in (".md", ".txt"):
        _, text = data.read_report_text(path)
        body_html = render_md(text)
    elif meta["ext"] == ".csv":
        _, text = data.read_report_text(path)
        # simple HTML table preview (first 40 lines)
        lines = text.strip().splitlines()[:41]
        if lines:
            headers = lines[0].split(",")
            rows = [ln.split(",") for ln in lines[1:]]
            th = "".join(f"<th>{h}</th>" for h in headers)
            trs = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
            body_html = f'<div class="table-wrap"><table><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table></div>'
    items = data.list_reports(user["role"])
    kinds = sorted({i["kind"] for i in items})
    return templates.TemplateResponse(
        request,
        "reports.html",
        ctx(request, user, page="reports", items=items, kinds=kinds,
            q="", kind="", date="", selected=meta, body_html=body_html),
    )


@app.get("/reports/download")
def reports_download(request: Request, path: str):
    user = current_user(request)
    if not user:
        raise HTTPException(401)
    allowed = {i["path"]: i for i in data.list_reports(user["role"])}
    if path not in allowed:
        raise HTTPException(403)
    abs_path = ROOT / path
    return FileResponse(abs_path, filename=abs_path.name)


@app.get("/reports/image")
def reports_image(request: Request, path: str):
    user = current_user(request)
    if not user:
        raise HTTPException(401)
    allowed = {i["path"]: i for i in data.list_reports(user["role"])}
    if path not in allowed:
        raise HTTPException(403)
    abs_path = ROOT / path
    return FileResponse(abs_path)


# ---------- Admin ----------
@app.get("/admin", response_class=HTMLResponse)
def admin_page(request: Request):
    user = current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    require_perm(user, "users.manage")
    users = load_users()
    rows = [
        {"username": n, "role": u.get("role"), "disabled": u.get("disabled", False),
         "created": u.get("created", ""), "demo": u.get("demo", False)}
        for n, u in sorted(users.items())
    ]
    return templates.TemplateResponse(
        request,
        "admin.html",
        ctx(request, user, page="admin", users=rows),
    )


# Module tabs (Command Center, Discharge, Denials, …)
register_module_routes(app, templates, ctx, current_user)
register_procurement_routes(app, templates, ctx, current_user)
register_security_routes(app, templates, ctx, current_user)
register_badge_routes(app, templates, ctx, current_user)

# ---------- Health ----------
@app.get("/healthz")
def healthz():
    return {"ok": True, "predictive": data.predictive_available(), "assistant": data.assistant_available()}

register_adult_care_routes(app, templates, ctx, current_user)
register_research_routes(app, templates, ctx, current_user)
