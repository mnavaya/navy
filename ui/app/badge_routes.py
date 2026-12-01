"""Badge Access UI — places, registry, access log, simulate tap."""
from __future__ import annotations
from pathlib import Path
from typing import Callable

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from modules import badge_access as badges
from modules.permissions_ext import can as can_ext
from .guard import guard
from .tzutil import to_chicago

UI_ROOT = Path(__file__).resolve().parent.parent


def register(app: FastAPI, templates: Jinja2Templates, ctx: Callable, current_user: Callable) -> None:

    @app.get("/badges", response_class=HTMLResponse)
    def badges_home(request: Request):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "badges.view", "ui:badges_home")
        places = badges.list_places()
        registry = badges.list_badges()
        events = badges.recent_events(40) if can_ext(user, "access_log.view") else []
        return templates.TemplateResponse(
            request, "badges.html",
            ctx(request, user, page="badges",
                places=places, registry=registry, events=events,
                zone_levels=badges.ZONE_LEVELS,
                clearance_labels=badges.CLEARANCE_LABELS,
                can_manage=can_ext(user, "badges.manage"),
                can_places=can_ext(user, "places.manage"),
                can_simulate=can_ext(user, "badges.simulate"),
                can_log=can_ext(user, "access_log.view"),
                to_chicago=to_chicago,
                flash=request.query_params.get("flash"),
                err=request.query_params.get("err")),
        )

    @app.get("/badges/log", response_class=HTMLResponse)
    def badges_log(request: Request):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "access_log.view", "ui:badges_log")
        events = badges.recent_events(100)
        return templates.TemplateResponse(
            request, "badges_log.html",
            ctx(request, user, page="badges", events=events, to_chicago=to_chicago),
        )

    @app.post("/badges/places/{place_id}/update")
    def place_update(
        request: Request, place_id: str,
        name: str = Form(""),
        zone_level: str = Form(...),
        min_clearance: int = Form(...),
        required_roles: str = Form(""),
        active: str = Form("1"),
    ):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "places.manage", f"ui:place_update:{place_id}")
        roles = [r.strip() for r in required_roles.split(",") if r.strip()]
        try:
            badges.update_place(
                user, place_id, name=name or None, zone_level=zone_level,
                min_clearance=min_clearance, required_roles=roles,
                active=active in ("1", "true", "on", "yes"),
            )
        except (ValueError, KeyError) as e:
            return RedirectResponse(f"/badges?err={e}", status_code=303)
        return RedirectResponse("/badges?flash=place_updated", status_code=303)

    @app.post("/badges/issue")
    def badge_issue(
        request: Request,
        badge_id: str = Form(...),
        username: str = Form(...),
        clearance: int = Form(1),
        pin: str = Form(""),
        note: str = Form(""),
    ):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "badges.manage", "ui:badge_issue")
        try:
            badges.issue_badge(user, badge_id, username, clearance=clearance,
                               pin=pin or None, note=note)
        except ValueError as e:
            return RedirectResponse(f"/badges?err={e}", status_code=303)
        return RedirectResponse("/badges?flash=issued", status_code=303)

    @app.post("/badges/{badge_id}/revoke")
    def badge_revoke(request: Request, badge_id: str, note: str = Form("")):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "badges.manage", f"ui:badge_revoke:{badge_id}")
        try:
            badges.set_badge_status(user, badge_id, "revoked", note=note)
        except (ValueError, KeyError) as e:
            return RedirectResponse(f"/badges?err={e}", status_code=303)
        return RedirectResponse("/badges?flash=revoked", status_code=303)

    @app.post("/badges/{badge_id}/lost")
    def badge_lost(request: Request, badge_id: str, note: str = Form("")):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "badges.manage", f"ui:badge_lost:{badge_id}")
        try:
            badges.set_badge_status(user, badge_id, "lost", note=note)
        except (ValueError, KeyError) as e:
            return RedirectResponse(f"/badges?err={e}", status_code=303)
        return RedirectResponse("/badges?flash=lost", status_code=303)

    @app.post("/badges/{badge_id}/reactivate")
    def badge_reactivate(request: Request, badge_id: str):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "badges.manage", f"ui:badge_reactivate:{badge_id}")
        try:
            badges.set_badge_status(user, badge_id, "active")
        except (ValueError, KeyError) as e:
            return RedirectResponse(f"/badges?err={e}", status_code=303)
        return RedirectResponse("/badges?flash=reactivated", status_code=303)

    @app.post("/badges/simulate")
    def badge_simulate(
        request: Request,
        badge_id: str = Form(...),
        place_id: str = Form(...),
    ):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "badges.simulate", "ui:badge_simulate")
        result = badges.record_tap(badge_id, place_id, actor=user)
        flash = f"tap_{'ok' if result['granted'] else 'deny'}:{result['reason']}"
        return RedirectResponse(f"/badges?flash={flash}", status_code=303)

    @app.get("/badges/log/partial", response_class=HTMLResponse)
    def log_partial(request: Request):
        user = current_user(request)
        if not user:
            raise HTTPException(401)
        guard(user, "access_log.view", "ui:badges_log_poll")
        events = badges.recent_events(40)
        return templates.TemplateResponse(
            request, "partials/badge_events.html",
            ctx(request, user, events=events, to_chicago=to_chicago),
        )
