"""Module-backed tabs registered onto the FastAPI app."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Callable

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from modules import audit, capacity, denials, discharge, interop, quality, sustainability, workforce
from modules.permissions_ext import can as can_ext

from .guard import guard
from .tzutil import df_chicago, to_chicago

UI_ROOT = Path(__file__).resolve().parent.parent


def _plot_div(fig: go.Figure, height: int = 320) -> str:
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


def _records(df: pd.DataFrame, limit: int | None = 100) -> list[dict]:
    if df is None or getattr(df, "empty", True):
        return []
    out = df if limit is None else df.head(limit)
    return json.loads(out.to_json(orient="records", date_format="iso"))


def register(app: FastAPI, templates: Jinja2Templates, ctx: Callable, current_user: Callable) -> None:
    """Attach module tab routes to app."""

    @app.get("/command", response_class=HTMLResponse)
    def command_center(request: Request):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "capacity.read", "ui:command_center")
        snap = capacity.snapshot()
        by = snap["by_ward"].copy()
        bott = snap["bottlenecks"]
        transfers = df_chicago(snap["transfers_24h"], ["t"])
        fig = go.Figure()
        fig.add_trace(go.Bar(name="Occupied", x=by["ward_name"], y=by["occupied"]))
        fig.add_trace(go.Bar(name="Available", x=by["ward_name"], y=by["available"]))
        if "cleaning" in by.columns:
            fig.add_trace(go.Bar(name="Cleaning", x=by["ward_name"], y=by["cleaning"]))
        fig.update_layout(barmode="stack", title="Beds by ward", xaxis_tickangle=-30)
        sim = request.session.get("last_surge_sim")
        sim_chart = None
        if sim and sim.get("timeline"):
            tl = pd.DataFrame(sim["timeline"])
            f2 = go.Figure()
            f2.add_trace(go.Scatter(x=tl["hour"], y=tl["occupancy_pct"], name="Occupancy %", mode="lines"))
            f2.add_trace(go.Scatter(x=tl["hour"], y=tl["boarders"], name="Boarders", mode="lines", yaxis="y2"))
            f2.update_layout(title="Last surge simulation", yaxis=dict(title="Occupancy %"),
                             yaxis2=dict(title="Boarders", overlaying="y", side="right"))
            sim_chart = _plot_div(f2, 360)
        wards = sorted(by["ward_id"].astype(str).unique().tolist())
        return templates.TemplateResponse(
            request, "command.html",
            ctx(request, user, page="command", as_of=to_chicago(snap["as_of"]),
                occ=snap["hospital_occupancy_pct"], waiting=snap["waiting_for_bed"],
                wards=_records(by, None), bottlenecks=_records(bott, None),
                transfers=_records(transfers, 40), ward_chart=_plot_div(fig, 360),
                can_simulate=can_ext(user, "capacity.simulate"), ward_ids=wards,
                sim=sim, sim_chart=sim_chart),
        )

    @app.post("/command/simulate")
    def command_simulate(
        request: Request,
        er_arrival_pct: float = Form(0),
        staffing_loss_pct: float = Form(0),
        hours: int = Form(72),
        closed_wards: list[str] | None = Form(None),
    ):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "capacity.simulate", "ui:surge_simulator")
        if closed_wards is None:
            closed_wards = []
        elif isinstance(closed_wards, str):
            closed_wards = [closed_wards] if closed_wards else []
        closed_wards = [w for w in closed_wards if w]
        hours = max(1, min(int(hours), 168))
        result = capacity.simulate_surge(
            er_arrival_pct=float(er_arrival_pct),
            closed_wards=closed_wards,
            staffing_loss_pct=float(staffing_loss_pct),
            hours=hours,
        )
        tl = result["timeline"].copy()
        request.session["last_surge_sim"] = {
            "peak_boarders": result["peak_boarders"],
            "peak_occupancy_pct": result["peak_occupancy_pct"],
            "params": result["params"],
            "assumptions": result["assumptions"],
            "timeline": json.loads(tl.to_json(orient="records", date_format="iso")),
        }
        audit.log_event(user, "capacity.simulate", "ui:surge_simulator", "success",
                        detail={"params": result["params"]})
        return RedirectResponse("/command", status_code=303)

    @app.get("/discharge", response_class=HTMLResponse)
    def discharge_page(request: Request):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "discharge.read", "ui:discharge")
        exp = df_chicago(discharge.expected_discharges(), ["expected_discharge_ts"])
        dbn = discharge.discharge_before_noon()
        avoid = df_chicago(discharge.avoidable_day_list(), ["expected_discharge_ts"])
        return templates.TemplateResponse(
            request, "discharge.html",
            ctx(request, user, page="discharge",
                expected=_records(exp.sort_values("los_so_far_h", ascending=False), 80),
                dbn=_records(dbn, None), avoid=_records(avoid, 80)),
        )

    @app.get("/denials", response_class=HTMLResponse)
    def denials_page(request: Request):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        has_denials = can_ext(user, "denials.read")
        has_pt = can_ext(user, "price_transparency.read")
        if not (has_denials or has_pt):
            raise HTTPException(403, "Missing denials / price transparency permission")
        risk_payer = risk_cc = backtest = None
        if has_denials:
            guard(user, "denials.read", "ui:denials")
            risk_payer = _records(denials.risk_by("payer_class"), None)
            risk_cc = _records(denials.risk_by("cost_center_id"), 40)
            bt = denials.train_and_backtest()
            backtest = {
                "auc": bt["backtest_auc"], "cutoff_date": str(bt["cutoff_date"]),
                "threshold_denial_rate": bt.get("threshold_denial_rate"),
                "coefficients": _records(bt["coefficients"].head(20), None),
            }
        checklist = None
        if has_pt:
            guard(user, "price_transparency.read", "ui:price_transparency")
            checklist = _records(denials.price_transparency_checklist(), None)
        return templates.TemplateResponse(
            request, "denials.html",
            ctx(request, user, page="denials", has_denials=has_denials, has_pt=has_pt,
                risk_payer=risk_payer, risk_cc=risk_cc, backtest=backtest, checklist=checklist,
                auc_caveat=(
                    "Backtest AUC is inflated by synthetic payer-driven labels "
                    "(batch denial rate top-quartile). Demo of the workflow only — not a validated model."
                )),
        )

    @app.get("/workforce", response_class=HTMLResponse)
    def workforce_page(request: Request):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "workforce.read", "ui:workforce")
        ratios = workforce.ratios()
        flags = None
        if can_ext(user, "workforce.flags.read"):
            guard(user, "workforce.flags.read", "ui:workforce_flags")
            flags = _records(workforce.fatigue_flags().sort_values("ot_hours_14d", ascending=False), 60)
        fig = go.Figure()
        if not ratios.empty:
            r = ratios.copy()
            label = r["unit"].astype(str) + " / " + r["shift"].astype(str)
            fig.add_trace(go.Bar(name="Patients/RN", x=label, y=r["patients_per_rn"]))
            fig.add_trace(go.Scatter(name="Reference", x=label, y=r["reference_ppr"], mode="markers"))
            fig.update_layout(title="Patients per RN vs reference", xaxis_tickangle=-40)
        return templates.TemplateResponse(
            request, "workforce.html",
            ctx(request, user, page="workforce", ratios=_records(ratios, None), flags=flags,
                chart=_plot_div(fig, 380) if not ratios.empty else None,
                flags_label="SYNTHETIC EXAMPLE roster — de-identified IDs from unit counts; not real staff."),
        )

    @app.get("/audit", response_class=HTMLResponse)
    def audit_page(request: Request):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "audit.read", "ui:audit")
        guard(user, "audit.verify", "ui:audit_verify")
        events = audit.read_events(limit=200)
        if not events.empty and "ts" in events.columns:
            events = df_chicago(events, ["ts"])
        status = audit.verify()
        return templates.TemplateResponse(
            request, "audit.html",
            ctx(request, user, page="audit",
                events=_records(events.sort_values("seq", ascending=False) if not events.empty else events, 200),
                verify=status),
        )

    @app.get("/interop", response_class=HTMLResponse)
    def interop_page(request: Request):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "interop.export", "ui:interop")
        bundle = interop.export_bundle(limit=50)
        validation = interop.validate_bundle(bundle)
        return templates.TemplateResponse(
            request, "interop.html",
            ctx(request, user, page="interop", validation=validation,
                resource_counts=validation.get("resource_counts", {}),
                note="FHIR R4 synthetic bundle — Patient stubs id+gender only; tagged urn:rgh:synthetic."),
        )

    @app.get("/interop/download")
    def interop_download(request: Request):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "interop.export", "ui:interop_download")
        path = UI_ROOT / "data" / "fhir_bundle_export.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        interop.write_bundle(path, limit=200)
        audit.log_event(user, "interop.export", "ui:interop_download", "success",
                        detail={"file": path.name})
        return FileResponse(path, filename="rgh_fhir_bundle_SYNTHETIC.json",
                            media_type="application/fhir+json")

    @app.get("/sustainability", response_class=HTMLResponse)
    def sustainability_page(request: Request):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "sustainability.read", "ui:sustainability")
        m = sustainability.metrics()
        daily = m.get("daily")
        chart = None
        if daily is not None and not getattr(daily, "empty", True):
            d = daily.tail(30)
            fig = go.Figure()
            xcol = "date" if "date" in d.columns else d.columns[0]
            for ycol in ("kwh", "electricity_kwh", "co2e_kg", "waste_kg"):
                if ycol in d.columns:
                    fig.add_trace(go.Scatter(x=d[xcol].astype(str), y=d[ycol], mode="lines+markers", name=ycol))
            fig.update_layout(title="Daily sustainability series (SYNTHETIC EXAMPLE)")
            chart = _plot_div(fig, 300)
        return templates.TemplateResponse(
            request, "sustainability.html",
            ctx(request, user, page="sustainability", metrics=m, chart=chart,
                daily=_records(daily.tail(14), None) if daily is not None else []),
        )

    @app.get("/quality", response_class=HTMLResponse)
    def quality_page(request: Request):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        guard(user, "quality.read", "ui:quality")
        return templates.TemplateResponse(
            request, "quality.html",
            ctx(request, user, page="quality",
                ed=_records(quality.ed_throughput(days=7), None),
                horizon=_records(quality.regulatory_horizon(), None)),
        )
