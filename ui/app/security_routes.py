"""Security & Safety UI — panic, live board (HTMX poll), CCTV stubs."""
from __future__ import annotations
from pathlib import Path
from typing import Callable

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from modules import security as sec
from modules.permissions_ext import can as can_ext
from .guard import guard
from .tzutil import to_chicago

UI_ROOT = Path(__file__).resolve().parent.parent


def register(app: FastAPI, templates: Jinja2Templates, ctx: Callable, current_user: Callable) -> None:

    @app.get("/security", response_class=HTMLResponse)
    def security_home(request: Request):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        # board if permitted else raise form only
        has_board = can_ext(user, "security.board")
        if has_board:
            guard(user, "security.board", "ui:security_board")
        elif can_ext(user, "security.raise"):
            guard(user, "security.raise", "ui:security_home")
        else:
            raise HTTPException(403)
        alerts = sec.list_alerts(active_only=True) if has_board else []
        return templates.TemplateResponse(
            request, "security.html",
            ctx(request, user, page="security",
                alerts=alerts, codes=sec.code_types(), wards=sec.wards(),
                has_board=has_board, has_cctv=can_ext(user, "security.cctv.view"),
                escalation_min=sec.ACK_ESCALATION_MINUTES, to_chicago=to_chicago,
                banner_extra="Code Blue = medical response routing only — not clinical advice."),
        )

    @app.get("/security/board/partial", response_class=HTMLResponse)
    def board_partial(request: Request):
        user = current_user(request)
        if not user:
            raise HTTPException(401)
        guard(user, "security.board", "ui:security_board_poll")
        alerts = sec.list_alerts(active_only=False, limit=40)
        return templates.TemplateResponse(
            request, "partials/security_board.html",
            ctx(request, user, alerts=alerts, to_chicago=to_chicago,
                escalation_min=sec.ACK_ESCALATION_MINUTES),
        )

    @app.post("/security/panic")
    def panic(
        request: Request,
        ward_id: str = Form(...),
        code_type: str = Form(...),
        location: str = Form(""),
        severity: str = Form(""),
        detail: str = Form(""),
    ):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "security.raise", "ui:security_panic")
        try:
            a = sec.raise_alert(
                user, ward_id=ward_id, code_type=code_type, location=location,
                severity=severity or None, detail=detail,
            )
        except ValueError as e:
            raise HTTPException(400, str(e))
        if can_ext(user, "security.board"):
            return RedirectResponse(f"/security/alert/{a['id']}", status_code=303)
        return RedirectResponse(f"/security/alert/{a['id']}", status_code=303)

    @app.get("/security/alert/{alert_id}", response_class=HTMLResponse)
    def alert_detail(request: Request, alert_id: str):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        # raiser or board role can view
        try:
            a = sec.get_alert(alert_id)
        except KeyError:
            raise HTTPException(404)
        if not (can_ext(user, "security.board") or a["raised_by"] == user["username"] or can_ext(user, "security.raise")):
            raise HTTPException(403)
        if can_ext(user, "security.board"):
            guard(user, "security.board", f"ui:alert:{alert_id}")
        return templates.TemplateResponse(
            request, "security_alert.html",
            ctx(request, user, page="security", alert=a, to_chicago=to_chicago,
                can_ack=can_ext(user, "security.respond") and a["status"] == "raised",
                can_resp=can_ext(user, "security.respond") and a["status"] == "acknowledged",
                can_resolve=can_ext(user, "security.resolve") and a["status"] in ("acknowledged", "responding")),
        )

    @app.post("/security/alert/{alert_id}/ack")
    def alert_ack(request: Request, alert_id: str):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "security.respond", f"ui:ack:{alert_id}")
        try:
            sec.acknowledge(user, alert_id)
        except (PermissionError, ValueError) as e:
            raise HTTPException(400, str(e))
        return RedirectResponse(f"/security/alert/{alert_id}", status_code=303)

    @app.post("/security/alert/{alert_id}/responding")
    def alert_resp(request: Request, alert_id: str):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "security.respond", f"ui:respond:{alert_id}")
        try:
            sec.responding(user, alert_id)
        except (PermissionError, ValueError) as e:
            raise HTTPException(400, str(e))
        return RedirectResponse(f"/security/alert/{alert_id}", status_code=303)

    @app.post("/security/alert/{alert_id}/resolve")
    def alert_resolve(request: Request, alert_id: str, incident_notes: str = Form("")):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "security.resolve", f"ui:resolve:{alert_id}")
        try:
            sec.resolve(user, alert_id, incident_notes=incident_notes)
        except (PermissionError, ValueError) as e:
            raise HTTPException(400, str(e))
        return RedirectResponse(f"/security/alert/{alert_id}", status_code=303)

    @app.get("/security/cctv", response_class=HTMLResponse)
    def cctv_panel(request: Request):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "security.cctv.view", "ui:cctv")
        cams = sec.list_cameras(user)
        return templates.TemplateResponse(
            request, "security_cctv.html",
            ctx(request, user, page="security", cameras=cams,
                vms=sec.vms_adapter_stub("genetec"),
                note="Privacy: no patient-room cameras by default. Feeds are placeholders — RTSP/HLS/VMS NOT CONNECTED."),
        )

    @app.post("/security/cctv/{camera_id}/view")
    def cctv_view(request: Request, camera_id: str):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "security.cctv.view", f"ui:cctv:{camera_id}")
        try:
            sec.view_camera(user, camera_id)
        except (PermissionError, KeyError) as e:
            raise HTTPException(403 if isinstance(e, PermissionError) else 404, str(e))
        return RedirectResponse("/security/cctv", status_code=303)
