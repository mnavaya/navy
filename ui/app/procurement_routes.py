"""Procurement UI routes."""
from __future__ import annotations
from pathlib import Path
from typing import Callable

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from modules import procurement as proc
from modules.permissions_ext import can as can_ext
from .guard import guard
from .tzutil import to_chicago

UI_ROOT = Path(__file__).resolve().parent.parent


def register(app: FastAPI, templates: Jinja2Templates, ctx: Callable, current_user: Callable) -> None:

    def _login(request: Request):
        user = current_user(request)
        if not user:
            return None
        return user

    @app.get("/procurement", response_class=HTMLResponse)
    def procurement_home(request: Request):
        user = _login(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "procurement.read", "ui:procurement")
        dash = None
        if can_ext(user, "procurement.dashboard"):
            guard(user, "procurement.dashboard", "ui:procurement_dashboard")
            dash = proc.dashboard()
        queue = proc.approval_queue(user) if any(
            can_ext(user, p) for p in (
                "procurement.approve_dept", "procurement.approve_finance", "procurement.approve_admin"
            )
        ) else []
        my_reqs = proc.list_requisitions(user=user)[:40]
        return templates.TemplateResponse(
            request, "procurement.html",
            ctx(request, user, page="procurement", dash=dash, queue=queue, my_reqs=my_reqs,
                threshold=proc.ADMIN_APPROVAL_THRESHOLD,
                disclaimer="EXAMPLE catalog prices — not real quotes. POs are printable only; supplier punchout/EDI NOT WIRED."),
        )

    @app.get("/procurement/new", response_class=HTMLResponse)
    def procurement_new(request: Request):
        user = _login(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "procurement.request", "ui:procurement_new")
        dept = user.get("department") or request.query_params.get("department_id")
        catalog = proc.list_catalog(department_id=dept) if dept else []
        suppliers = proc.list_suppliers(department_id=dept) if dept else []
        return templates.TemplateResponse(
            request, "procurement_form.html",
            ctx(request, user, page="procurement", departments=proc.list_departments(),
                dept=dept, catalog=catalog, suppliers=suppliers, req=None,
                disclaimer="All items labeled EXAMPLE — not live supplier pricing."),
        )

    @app.post("/procurement/new")
    def procurement_create(
        request: Request,
        title: str = Form(...),
        department_id: str = Form(...),
        notes: str = Form(""),
    ):
        user = _login(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "procurement.request", "ui:procurement_create")
        try:
            req = proc.create_requisition(user, title=title, department_id=department_id, notes=notes)
        except (PermissionError, ValueError) as e:
            raise HTTPException(400, str(e))
        return RedirectResponse(f"/procurement/req/{req['id']}", status_code=303)

    @app.get("/procurement/req/{req_id}", response_class=HTMLResponse)
    def procurement_req(request: Request, req_id: str):
        user = _login(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "procurement.read", f"ui:requisition:{req_id}")
        try:
            req = proc.get_requisition(req_id)
        except KeyError:
            raise HTTPException(404, "not found")
        # visibility: requester own; dept_head same dept; approvers/admins broader
        if user.get("role") == "requester" and req["requester"] != user["username"]:
            raise HTTPException(403, "not your requisition")
        if user.get("role") == "dept_head" and user.get("department") and req["department_id"] != user["department"]:
            if not can_ext(user, "procurement.approve_finance"):
                raise HTTPException(403, "wrong department")
        catalog = proc.list_catalog(department_id=req["department_id"])
        bud = proc.budget_for(req["department_id"])
        can_edit = req["status"] in ("draft", "rejected") and (
            req["requester"] == user["username"] or can_ext(user, "users.manage")
        )
        return templates.TemplateResponse(
            request, "procurement_req.html",
            ctx(request, user, page="procurement", req=req, catalog=catalog, budget=bud,
                can_edit=can_edit,
                can_submit=can_edit and can_ext(user, "procurement.request"),
                can_dept=can_ext(user, "procurement.approve_dept") and req["status"] == "submitted"
                         and req["requester"] != user["username"],
                can_fin=can_ext(user, "procurement.approve_finance") and req["status"] == "dept_approved"
                        and req["requester"] != user["username"],
                can_adm=can_ext(user, "procurement.approve_admin") and req["status"] == "finance_approved"
                        and req.get("needs_admin") and req["requester"] != user["username"],
                can_reject=(can_ext(user, "procurement.approve_dept") or can_ext(user, "procurement.approve_finance")
                            or can_ext(user, "procurement.approve_admin"))
                           and req["status"] in ("submitted", "dept_approved", "finance_approved")
                           and req["requester"] != user["username"],
                to_chicago=to_chicago,
                threshold=proc.ADMIN_APPROVAL_THRESHOLD),
        )

    @app.post("/procurement/req/{req_id}/add_line")
    def add_line(request: Request, req_id: str, sku: str = Form(...), qty: float = Form(...)):
        user = _login(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "procurement.request", f"ui:add_line:{req_id}")
        try:
            proc.add_line(user, req_id, sku, qty)
        except (PermissionError, ValueError) as e:
            raise HTTPException(400, str(e))
        return RedirectResponse(f"/procurement/req/{req_id}", status_code=303)

    @app.post("/procurement/req/{req_id}/remove_line")
    def remove_line(request: Request, req_id: str, line_id: str = Form(...)):
        user = _login(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "procurement.request", f"ui:remove_line:{req_id}")
        try:
            proc.remove_line(user, req_id, line_id)
        except (PermissionError, ValueError) as e:
            raise HTTPException(400, str(e))
        return RedirectResponse(f"/procurement/req/{req_id}", status_code=303)

    @app.post("/procurement/req/{req_id}/submit")
    def submit_req(request: Request, req_id: str):
        user = _login(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "procurement.request", f"ui:submit:{req_id}")
        try:
            proc.submit_requisition(user, req_id)
        except (PermissionError, ValueError) as e:
            raise HTTPException(400, str(e))
        return RedirectResponse(f"/procurement/req/{req_id}", status_code=303)

    @app.post("/procurement/req/{req_id}/approve")
    def approve_req(request: Request, req_id: str, level: str = Form(...)):
        user = _login(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        try:
            if level == "dept":
                guard(user, "procurement.approve_dept", f"ui:approve_dept:{req_id}")
                proc.approve_dept(user, req_id)
            elif level == "finance":
                guard(user, "procurement.approve_finance", f"ui:approve_finance:{req_id}")
                proc.approve_finance(user, req_id)
            elif level == "admin":
                guard(user, "procurement.approve_admin", f"ui:approve_admin:{req_id}")
                proc.approve_admin(user, req_id)
            else:
                raise HTTPException(400, "bad level")
        except PermissionError as e:
            raise HTTPException(403, str(e))
        except ValueError as e:
            raise HTTPException(400, str(e))
        req = proc.get_requisition(req_id)
        if req.get("po_number"):
            return RedirectResponse(f"/procurement/po/{req['po_number']}", status_code=303)
        return RedirectResponse(f"/procurement/req/{req_id}", status_code=303)

    @app.post("/procurement/req/{req_id}/reject")
    def reject_req(request: Request, req_id: str, reason: str = Form(...)):
        user = _login(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        try:
            proc.reject(user, req_id, reason)
        except PermissionError as e:
            raise HTTPException(403, str(e))
        except ValueError as e:
            raise HTTPException(400, str(e))
        return RedirectResponse(f"/procurement/req/{req_id}", status_code=303)

    @app.get("/procurement/po/{po_number}", response_class=HTMLResponse)
    def po_view(request: Request, po_number: str):
        user = _login(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "procurement.read", f"ui:po:{po_number}")
        try:
            po = proc.get_po(po_number)
        except KeyError:
            raise HTTPException(404)
        return templates.TemplateResponse(
            request, "procurement_po.html",
            ctx(request, user, page="procurement", po=po, to_chicago=to_chicago,
                can_receive=can_ext(user, "procurement.receive") and po["status"] in ("issued", "partially_received")),
        )

    @app.post("/procurement/po/{po_number}/receive")
    async def po_receive(request: Request, po_number: str):
        user = _login(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "procurement.receive", f"ui:receive:{po_number}")
        form = await request.form()
        receipts = []
        for key, val in form.items():
            if key.startswith("qty_") and val:
                receipts.append({"id": key[4:], "qty": float(val)})
        try:
            proc.receive_po(user, po_number, receipts, note=str(form.get("note") or ""))
        except (PermissionError, ValueError) as e:
            raise HTTPException(400, str(e))
        return RedirectResponse(f"/procurement/po/{po_number}", status_code=303)

    @app.get("/procurement/queue", response_class=HTMLResponse)
    def proc_queue(request: Request):
        user = _login(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "procurement.read", "ui:procurement_queue")
        return templates.TemplateResponse(
            request, "procurement_queue.html",
            ctx(request, user, page="procurement", queue=proc.approval_queue(user),
                threshold=proc.ADMIN_APPROVAL_THRESHOLD),
        )
