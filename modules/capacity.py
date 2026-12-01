"""Command-center snapshot + 72h what-if surge simulator (deterministic, operational)."""
from __future__ import annotations
import pandas as pd
from ._data import load, ts, as_of, current_inpatients

def snapshot() -> dict:
    beds = load("beds.csv")
    by = beds.pivot_table(index=["ward_id", "ward_name"], columns="status", values="bed_id", aggfunc="count", fill_value=0).reset_index()
    for c in ["occupied", "available", "cleaning", "reserved", "blocked_maintenance"]:
        if c not in by: by[c] = 0
    by["total"] = beds.groupby("ward_id").size().reindex(by.ward_id).values
    by["staffed_open"] = by.total - by.blocked_maintenance
    by["occupancy_pct"] = (100 * by.occupied / by.staffed_open).round(1)
    from .discharge import expected_discharges
    ed = expected_discharges()
    t = as_of()
    due = ed[ed.expected_discharge_ts <= t + pd.Timedelta(hours=24)].groupby("ward_id").size()
    by["pending_discharges_24h"] = by.ward_id.map(due).fillna(0).astype(int)
    e = load("patients_encounters.csv")
    waiting = e[e.current_status == "waiting_for_bed"]
    ev = load("bed_occupancy_events.csv"); ev["t"] = ts(ev.ts)
    occ = ev[ev.event_type == "occupy"].merge(beds[["bed_id", "ward_id"]], on="bed_id").sort_values("t")
    occ["prev_ward"] = occ.groupby("encounter_id").ward_id.shift()
    tr = occ[occ.prev_ward.notna() & (occ.prev_ward != occ.ward_id) & (occ.t >= t - pd.Timedelta(hours=24))]
    w = load("wait_times.csv"); w["t"] = ts(w.ts_hour); last = w[w.t == w.t.max()]
    bott = []
    for _, r in by.iterrows():
        if r.occupancy_pct >= 95: bott.append({"type": "ward_full", "where": r.ward_name, "detail": f"{r.occupancy_pct}% occupied"})
        if r.cleaning >= 3: bott.append({"type": "evs_turnover", "where": r.ward_name, "detail": f"{r.cleaning} beds in cleaning"})
    if len(waiting): bott.append({"type": "ed_boarding", "where": "ER/Casualty", "detail": f"{len(waiting)} admitted patients waiting for bed"})
    for _, r in last[last.patients_in_queue > 10].iterrows():
        bott.append({"type": "queue", "where": r.area, "detail": f"{int(r.patients_in_queue)} in queue"})
    tot = by[["occupied", "staffed_open"]].sum()
    return {"as_of": t.isoformat(), "hospital_occupancy_pct": round(100 * tot.occupied / tot.staffed_open, 1),
            "by_ward": by, "waiting_for_bed": int(len(waiting)), "transfers_24h": tr[["encounter_id", "prev_ward", "ward_id", "t"]].rename(columns={"prev_ward": "from_ward", "ward_id": "to_ward"}).reset_index(drop=True),
            "bottlenecks": pd.DataFrame(bott, columns=["type", "where", "detail"])}

ASSUMPTIONS = [
    "Baseline hourly ER+casualty arrivals = mean by hour-of-day over the last 28 days of wait_times.csv.",
    "Admission conversion = historical share of ER/casualty encounters that became inpatient (patients_encounters.csv).",
    "Baseline discharges/hour = current census / historical median inpatient LOS (Little's law; event log is too sparse after mid-Sep to count vacates); discharge capacity scales with RN staffing (staffing_loss_pct reduces discharges and effective staffed beds proportionally).",
    "Non-ED admissions (direct, OPD, transfers) are set so that the no-surge baseline is in steady state (admits = discharges).",
    "Unit closure removes all beds in the listed wards; their current patients are assumed relocated (count against remaining capacity).",
    "Bed turnover (cleaning) is not modelled separately; deterministic flow model, no randomness. Admitted patients who find no bed become boarders (FIFO). Not a clinical forecast.",
]

def simulate_surge(er_arrival_pct: float = 0.0, closed_wards: list[str] | None = None, staffing_loss_pct: float = 0.0, hours: int = 72) -> dict:
    closed_wards = closed_wards or []
    beds = load("beds.csv"); e = load("patients_encounters.csv"); w = load("wait_times.csv"); ev = load("bed_occupancy_events.csv")
    t0 = as_of(); w["t"] = ts(w.ts_hour); w = w[(w.t > t0 - pd.Timedelta(days=28)) & w.area.isin(["er", "casualty"])]
    hourly = w.groupby([w.t.dt.tz_convert("America/Chicago").dt.hour, "t"]).arrivals.sum().groupby(level=0).mean()
    ed = e[e.source.isin(["er", "casualty"])]; conv = (ed.encounter_type == "inpatient").mean()
    from .discharge import _hist
    occ0 = int((beds.status == "occupied").sum()); med_los_h = float(_hist().los_h.median())
    base_dis = occ0 / med_los_h  # Little's law: throughput = census / LOS
    other_adm = max(base_dis - hourly.mean() * conv, 0)  # direct/OPD/transfer admits that keep baseline in steady state
    dis_per_h = base_dis * (1 - staffing_loss_pct / 100)
    cap = int((~beds.ward_id.isin(closed_wards) & (beds.status != "blocked_maintenance")).sum() * (1 - staffing_loss_pct / 100))
    occ = int((beds.status == "occupied").sum()); board = int((e.current_status == "waiting_for_bed").sum())
    rows = []
    for h in range(hours):
        t = t0 + pd.Timedelta(hours=h + 1)
        arr = hourly.get(t.tz_convert("America/Chicago").hour, hourly.mean()) * (1 + er_arrival_pct / 100)
        adm = arr * conv + other_adm
        occ = max(occ - dis_per_h, 0)
        demand = board + adm; free = max(cap - occ, 0); placed = min(demand, free)
        occ += placed; board = demand - placed
        rows.append({"hour": h + 1, "ts": t.isoformat(), "arrivals": round(arr, 1), "admits": round(adm, 2), "occupied": round(occ, 1),
                     "capacity": cap, "occupancy_pct": round(100 * occ / cap, 1) if cap else None, "boarders": round(board, 1)})
    df = pd.DataFrame(rows)
    return {"timeline": df, "peak_boarders": float(df.boarders.max()), "peak_occupancy_pct": float(df.occupancy_pct.max()),
            "params": {"er_arrival_pct": er_arrival_pct, "closed_wards": closed_wards, "staffing_loss_pct": staffing_loss_pct, "hours": hours,
                       "admit_conversion": round(float(conv), 3), "discharges_per_hour": round(dis_per_h, 2), "other_admits_per_hour": round(float(other_adm), 2)}, "assumptions": ASSUMPTIONS}
