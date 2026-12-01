"""Read-only data helpers for RGH UI. Does not edit source CSVs or brief scripts."""
from __future__ import annotations
import json
import re
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd

from .paths import (
    ROOT, CHARTS, FINANCE, FINANCE_CHARTS, MARKET, PREDICTIVE, PREDICTIVE_OUT, ASSISTANT, ASK_PY,
)
from .approvals import load_decisions

SNAPSHOT = datetime(2026, 11, 4, 7, 0, 0)  # America/Chicago wall; display only
SNAPSHOT_DATE = date(2026, 11, 4)


def _read_csv(path: Path, **kw) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path, **kw)


def beds_df() -> pd.DataFrame:
    return _read_csv(ROOT / "beds.csv")


def allocations_df() -> pd.DataFrame:
    return _read_csv(ROOT / "allocations.csv")


def staffing_df() -> pd.DataFrame:
    return _read_csv(ROOT / "staffing.csv")


def wait_times_df() -> pd.DataFrame:
    return _read_csv(ROOT / "wait_times.csv")


def finance_kpis_df() -> pd.DataFrame:
    return _read_csv(FINANCE / "finance_kpis.csv")


def revenue_daily_df() -> pd.DataFrame:
    return _read_csv(FINANCE / "revenue_daily.csv")


def expense_daily_df() -> pd.DataFrame:
    return _read_csv(FINANCE / "expense_daily.csv")


def market_intel_df() -> pd.DataFrame:
    return _read_csv(MARKET / "market_intel.csv")


def medications_df() -> pd.DataFrame:
    return _read_csv(ROOT / "medications.csv")


def overview_kpis() -> dict[str, Any]:
    beds = beds_df()
    total = len(beds) if len(beds) else 350
    occupied = int((beds["status"] == "occupied").sum()) if len(beds) else 0
    available = int((beds["status"] == "available").sum()) if len(beds) else 0
    occupancy = round(100.0 * occupied / total, 1) if total else 0.0

    wt = wait_times_df()
    boarders = 0
    er_visits = 0
    dtp = None
    lwbs = 0
    prior_date = date.fromordinal(SNAPSHOT_DATE.toordinal() - 1)
    # ER visits: count ed_visit encounters on prior calendar day (wait_times hourly arrivals overcount)
    enc = _read_csv(ROOT / "patients_encounters.csv", usecols=["arrival_ts", "source", "encounter_type"])
    if len(enc):
        enc = enc.copy()
        enc["_d"] = pd.to_datetime(enc["arrival_ts"], utc=True, errors="coerce").dt.date
        er_visits = int(((enc["_d"] == prior_date) & (enc["encounter_type"] == "ed_visit")).sum())
    if len(wt):
        wt = wt.copy()
        wt["_ts"] = pd.to_datetime(wt["ts_hour"], utc=True, errors="coerce")
        day = wt[wt["_ts"].dt.date == SNAPSHOT_DATE]
        prior = wt[wt["_ts"].dt.date == prior_date]
        if len(day):
            latest = day["_ts"].max()
            hour = day[day["_ts"] == latest]
            boarders = int(hour["patients_boarding"].fillna(0).max())  # boarders is a level, not sum across areas
            # prefer ER boarding count if present
            er_b = hour[hour["area"] == "er"]["patients_boarding"]
            if len(er_b):
                boarders = int(er_b.fillna(0).iloc[0])
            er_hour = hour[hour["area"] == "er"]
            if len(er_hour):
                dtp = float(er_hour.iloc[0]["median_door_to_provider_min"])
        use = prior if len(prior) else day
        if len(use):
            lwbs = int(use[use["area"].isin(["er", "casualty"])]["lwbs"].fillna(0).sum())

    # Prefer ops brief summary JSON if present
    summary_path = ROOT / f"_ops_brief_summary_{SNAPSHOT_DATE.isoformat()}.json"
    if summary_path.exists():
        try:
            s = json.loads(summary_path.read_text())
            boarders = s.get("boarders", boarders)
            occupancy = s.get("occupancy_pct", occupancy)
            dtp = s.get("er_dtp_min", dtp)
        except Exception:
            pass

    fk = finance_kpis_df()
    net_rev = margin = None
    if len(fk):
        # last full day before snapshot if partial
        fk = fk.copy()
        fk["date"] = pd.to_datetime(fk["date"]).dt.date
        full = fk[fk.get("is_partial_day", False) != True] if "is_partial_day" in fk.columns else fk
        # coerce is_partial_day
        if "is_partial_day" in fk.columns:
            mask = ~fk["is_partial_day"].astype(str).str.lower().isin(["true", "1", "yes"])
            full = fk[mask]
        row = full[full["date"] < SNAPSHOT_DATE].tail(1)
        if len(row) == 0:
            row = fk.tail(1)
        r = row.iloc[0]
        net_rev = float(r["net_revenue"])
        margin = float(r["operating_margin_pct"]) if "operating_margin_pct" in r else None

    return {
        "snapshot": SNAPSHOT_DATE.isoformat(),
        "occupancy_pct": occupancy,
        "occupied": occupied,
        "total_beds": total,
        "available": available,
        "boarders": boarders,
        "er_visits": er_visits,
        "dtp_min": dtp,
        "lwbs": lwbs,
        "net_revenue": net_rev,
        "margin_pct": margin,
    }


def ward_occupancy() -> list[dict[str, Any]]:
    beds = beds_df()
    if beds.empty:
        return []
    g = beds.groupby("ward_name").agg(
        total=("bed_id", "count"),
        occupied=("status", lambda s: (s == "occupied").sum()),
        available=("status", lambda s: (s == "available").sum()),
        cleaning=("status", lambda s: (s == "cleaning").sum()),
        reserved=("status", lambda s: (s == "reserved").sum()),
        blocked=("status", lambda s: (s == "blocked_maintenance").sum()),
    ).reset_index()
    g["occupancy_pct"] = (100.0 * g["occupied"] / g["total"]).round(1)
    return g.sort_values("occupancy_pct", ascending=False).to_dict(orient="records")


def boarders_list() -> list[dict[str, Any]]:
    """Current boarding patients from encounters with boarding_start_ts and status boarding-ish."""
    enc = _read_csv(ROOT / "patients_encounters.csv")
    if enc.empty:
        return []
    enc = enc.copy()
    status = enc["current_status"].astype(str).str.lower()
    boarding = enc[enc["boarding_start_ts"].notna() & status.isin(["boarding", "waiting_for_bed", "ed_boarding", "in_ed"])]
    if boarding.empty:
        # fallback: open encounters with boarding_start and no disposition
        boarding = enc[enc["boarding_start_ts"].notna() & enc["disposition_ts"].isna()]
    if boarding.empty:
        return []
    boarding = boarding.copy()
    boarding["boarding_start_ts"] = pd.to_datetime(boarding["boarding_start_ts"], utc=True, errors="coerce")
    snap = pd.Timestamp("2026-11-04T07:00:00-06:00")
    boarding["boarding_hours"] = ((snap - boarding["boarding_start_ts"]).dt.total_seconds() / 3600).round(1)
    cols = ["encounter_id", "source", "required_level_of_care", "required_isolation",
            "required_equipment", "target_department", "boarding_hours", "esi_or_priority"]
    for c in cols:
        if c not in boarding.columns:
            boarding[c] = None
    return boarding.nlargest(20, "boarding_hours")[cols].to_dict(orient="records")


def high_risk_proposed() -> list[dict[str, Any]]:
    alloc = allocations_df()
    if alloc.empty:
        return []
    decisions = load_decisions()
    # Prefer latest snapshot day
    a = alloc.copy()
    a["ts"] = pd.to_datetime(a["ts"], utc=True, errors="coerce")
    proposed = a[(a["status"] == "proposed") & (a["risk_flag"].astype(str).str.lower() != "low")]
    # keep most recent day first
    proposed = proposed.sort_values("ts", ascending=False)
    # de-dupe by allocation_id
    rows = []
    for _, r in proposed.iterrows():
        aid = r["allocation_id"]
        d = decisions.get(aid)
        rows.append({
            "allocation_id": aid,
            "ts": str(r.get("ts", "")),
            "encounter_id": r.get("encounter_id"),
            "proposed_bed_id": r.get("proposed_bed_id"),
            "score": r.get("score"),
            "risk_flag": r.get("risk_flag"),
            "reason_code": r.get("reason_code"),
            "constraints_met": r.get("constraints_met"),
            "ui_decision": d.get("action") if d else None,
            "ui_approver": d.get("approver") if d else None,
            "ui_ts": d.get("ts") if d else None,
        })
    return rows


def staffing_recent(days: int = 3) -> pd.DataFrame:
    s = staffing_df()
    if s.empty:
        return s
    s = s.copy()
    s["shift_date"] = pd.to_datetime(s["shift_date"]).dt.date
    cutoff = date.fromordinal(SNAPSHOT_DATE.toordinal() - days)
    return s[s["shift_date"] >= cutoff].sort_values(["shift_date", "shift", "unit"], ascending=[False, True, True])


def staffing_gaps(df: pd.DataFrame | None = None) -> list[dict[str, Any]]:
    s = df if df is not None else staffing_recent()
    if s is None or s.empty:
        return []
    s = s.copy()
    s["rn_gap"] = s["budgeted_rn"] - s["actual_rn"]
    s["tech_gap"] = s["budgeted_tech"] - s["actual_tech"]
    gaps = s[(s["rn_gap"] > 0) | (s["tech_gap"] > 0)]
    return gaps.head(40).to_dict(orient="records")


def finance_trend(days: int = 14) -> pd.DataFrame:
    fk = finance_kpis_df()
    if fk.empty:
        return fk
    fk = fk.copy()
    fk["date"] = pd.to_datetime(fk["date"]).dt.date
    cutoff = date.fromordinal(SNAPSHOT_DATE.toordinal() - days)
    return fk[fk["date"] >= cutoff].sort_values("date")


def market_items_for_role(role: str) -> list[dict[str, Any]]:
    from scripts.access_control import can_read_market_area
    user = {"username": "_", "role": role}
    m = market_intel_df()
    if m.empty:
        return []
    rows = []
    for _, r in m.sort_values("date", ascending=False).iterrows():
        area = str(r.get("area", ""))
        if not can_read_market_area(user, area):
            continue
        rows.append(r.to_dict())
    return rows


def latest_file(pattern: str, directory: Path) -> Path | None:
    files = sorted(directory.glob(pattern))
    return files[-1] if files else None


def latest_ops_brief() -> tuple[Path | None, str]:
    p = latest_file("morning-brief-*.md", ROOT)
    return p, (p.read_text() if p and p.exists() else "")


def latest_cfo_brief() -> tuple[Path | None, str]:
    p = latest_file("cfo-brief-*.md", FINANCE)
    return p, (p.read_text() if p and p.exists() else "")


def latest_forecast_md() -> tuple[Path | None, str]:
    if not PREDICTIVE.exists():
        return None, ""
    p = latest_file("forecast-*.md", PREDICTIVE)
    return p, (p.read_text() if p and p.exists() else "")


def latest_market_digest() -> tuple[Path | None, str]:
    p = latest_file("digest-*.md", MARKET)
    return p, (p.read_text() if p and p.exists() else "")


def predictive_available() -> bool:
    return PREDICTIVE_OUT.exists() and any(PREDICTIVE_OUT.glob("*.csv"))


def assistant_available() -> bool:
    return ASK_PY.exists()


def load_forecast_csv(name: str) -> pd.DataFrame:
    return _read_csv(PREDICTIVE_OUT / name)


def list_reports(role: str) -> list[dict[str, Any]]:
    """Build report library entries filtered by role permissions."""
    from scripts.access_control import can
    user = {"username": "_", "role": role}
    items: list[dict[str, Any]] = []

    def add(kind, title, path: Path, date_str, perm_ok, extra=None):
        if not perm_ok or not path.exists():
            return
        items.append({
            "kind": kind,
            "title": title,
            "path": str(path.relative_to(ROOT)),
            "abs": str(path),
            "date": date_str,
            "name": path.name,
            "ext": path.suffix.lower(),
            **(extra or {}),
        })

    date_re = re.compile(r"(20\d{2}-\d{2}-\d{2})")

    if can(user, "ops.summary.read"):
        for p in sorted(ROOT.glob("morning-brief-*.md")):
            m = date_re.search(p.name)
            add("ops_brief", f"Ops morning brief {m.group(1) if m else p.stem}", p,
                m.group(1) if m else "", True)
        for p in sorted(CHARTS.glob("*.png")):
            add("ops_chart", p.stem.replace("_", " ").title(), p, "", True, {"image": True})

    if can(user, "finance.cfo_brief") or can(user, "finance.read"):
        for p in sorted(FINANCE.glob("cfo-brief-*.md")):
            m = date_re.search(p.name)
            add("cfo_brief", f"CFO brief {m.group(1) if m else p.stem}", p,
                m.group(1) if m else "", True)
        for p in sorted(FINANCE_CHARTS.glob("*.png")):
            add("finance_chart", p.stem.replace("_", " ").title(), p, "", True, {"image": True})

    # Market digests — demand/regulatory for ops; all for cfo/analyst
    if can(user, "market_intel.read.demand") or can(user, "market_intel.read.all"):
        for p in sorted(MARKET.glob("digest-*.md")):
            m = date_re.search(p.name)
            add("market_digest", f"Market digest {m.group(1) if m else p.stem}", p,
                m.group(1) if m else "", True)

    # Forecasts — available to ops summary or finance readers
    if can(user, "ops.summary.read") or can(user, "finance.read"):
        if PREDICTIVE.exists():
            for p in sorted(PREDICTIVE.glob("forecast-*.md")):
                m = date_re.search(p.name)
                add("forecast", f"Forecast summary {m.group(1) if m else p.stem}", p,
                    m.group(1) if m else "", True)
            if PREDICTIVE_OUT.exists():
                for p in sorted(PREDICTIVE_OUT.glob("*.csv")):
                    add("forecast_csv", p.stem.replace("_", " ").title(), p, "", True)

    # newest first by date when present
    items.sort(key=lambda x: (x.get("date") or "", x["kind"], x["name"]), reverse=True)
    return items


def read_report_text(rel_path: str) -> tuple[Path, str]:
    path = (ROOT / rel_path).resolve()
    if not str(path).startswith(str(ROOT.resolve())):
        raise PermissionError("path escape")
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(rel_path)
    if path.suffix.lower() in (".md", ".txt", ".csv", ".json"):
        return path, path.read_text(errors="replace")
    return path, ""
