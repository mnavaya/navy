"""Acuity-adjusted nurse ratios by unit/shift and fatigue/overtime flags.

Staff-level flags use a SYNTHETIC EXAMPLE roster (staffing.csv only has unit-level counts): de-identified
IDs RN-<unit>-NNN are generated deterministically so that per-shift headcount equals actual_rn and overtime
hours are distributed across that shift's nurses. Flags are workload signals for scheduling, not judgments.
"""
from __future__ import annotations
import hashlib, numpy as np, pandas as pd
from ._data import load

# Acuity weights (ASSUMPTION, illustrative operational weights; tune locally)
ACUITY_WEIGHT = {"ICU": 2.5, "HDU/Stepdown": 1.67, "Isolation": 1.5, "Cardiology/Telemetry": 1.25, "Pediatrics": 1.25, "ER": 1.25, "Casualty": 1.25}
# Reference: California Title 22 §70217 minimum ratios (only US state with comprehensive mandated ratios) — used as an
# illustrative benchmark, patients per RN. Not a legal requirement for this synthetic hospital.
REFERENCE_PATIENTS_PER_RN = {"ICU": 2, "HDU/Stepdown": 3, "Cardiology/Telemetry": 4, "Pediatrics": 4, "ER": 4, "Casualty": 4,
                             "Isolation": 4, "Observation": 5, "Orthopedics": 5, "Surgical": 5, "MedSurg A": 5, "MedSurg B": 5}

def ratios(last_days: int = 14) -> pd.DataFrame:
    s = load("staffing.csv"); s = s[~s.unit.str.startswith("OPD")].copy(); d = pd.to_datetime(s.shift_date)
    s = s[d > d.max() - pd.Timedelta(days=last_days)]
    s["w"] = s.unit.map(ACUITY_WEIGHT).fillna(1.0)
    s["patients_per_rn"] = s.census_at_shift_start / s.actual_rn.replace(0, np.nan)
    s["acuity_adj_patients_per_rn"] = s.patients_per_rn * s.w
    s["reference_ppr"] = s.unit.map(REFERENCE_PATIENTS_PER_RN)
    s["rn_needed_at_reference"] = np.ceil(s.census_at_shift_start / s.reference_ppr)
    s["rn_gap"] = s.actual_rn - s.rn_needed_at_reference
    g = s.groupby(["unit", "shift"]).agg(shifts=("shift_date", "count"), avg_census=("census_at_shift_start", "mean"), avg_rn=("actual_rn", "mean"),
        patients_per_rn=("patients_per_rn", "mean"), acuity_adj_patients_per_rn=("acuity_adj_patients_per_rn", "mean"),
        reference_ppr=("reference_ppr", "first"), shifts_below_reference=("rn_gap", lambda x: int((x < 0).sum())),
        ot_hours=("hours_overtime", "sum"), sick_calls=("sick_calls", "sum")).reset_index()
    return g.round(2)

def synthetic_roster(seed: int = 7) -> pd.DataFrame:
    """SYNTHETIC EXAMPLE DATA. One row per (staff_id, shift)."""
    s = load("staffing.csv"); s = s[~s.unit.str.startswith("OPD")].sort_values(["shift_date", "shift"])
    rows = []
    for unit, g in s.groupby("unit"):
        rs = np.random.default_rng(int(hashlib.md5(f"{unit}{seed}".encode()).hexdigest()[:8], 16))
        pool = [f"RN-{hashlib.md5(unit.encode()).hexdigest()[:4].upper()}-{i:03d}" for i in range(int(g.actual_rn.max() * 4.2) + 2)]
        g = g.assign(o=g["shift"].map({"day": 0, "evening": 1, "night": 2})).sort_values(["shift_date", "o"])
        used, prev_night, cur = set(), set(), None
        for _, r in g.iterrows():
            if r.shift_date != cur:
                prev_night = {x["staff_id"] for x in rows[-200:] if x["unit"] == unit and x["shift_date"] == cur and x["shift"] == "night"}; used, cur = set(), r.shift_date
            elig = [p for p in pool if p not in used and p not in prev_night]
            # a few voluntary doubles/OT pickups: 5% chance one nurse from earlier today is allowed again
            if used and rs.random() < 0.05: elig.append(rs.choice(sorted(used)))
            n = int(r.actual_rn); ids = rs.choice(elig, size=min(n, len(set(elig))), replace=False); used |= set(ids)
            ot = rs.dirichlet(np.ones(len(ids))) * r.hours_overtime if len(ids) else []
            rows += [{"staff_id": i, "unit": unit, "shift_date": r.shift_date, "shift": r.shift, "ot_hours": round(float(o), 2), "synthetic": True} for i, o in zip(ids, ot)]
    return pd.DataFrame(rows)

def fatigue_flags(max_consecutive_days: int = 5, ot_hours_14d: float = 12.0, roster: pd.DataFrame | None = None) -> pd.DataFrame:
    r = roster if roster is not None else synthetic_roster()
    r = r.assign(d=pd.to_datetime(r.shift_date)); end = r.d.max(); recent = r[r.d > end - pd.Timedelta(days=14)]
    out = []
    for sid, g in recent.groupby("staff_id"):
        days = sorted(g.d.unique()); run = best = 1
        for a, b in zip(days, days[1:]):
            run = run + 1 if (b - a).days == 1 else 1; best = max(best, run)
        doubles = int((g.groupby("d").size() > 1).sum()); ot = g.ot_hours.sum(); nights = int((g["shift"] == "night").sum())
        reasons = [x for x, c in [(f">={max_consecutive_days} consecutive days", best >= max_consecutive_days), (f"OT>{ot_hours_14d}h/14d", ot > ot_hours_14d), ("double shift", doubles > 0)] if c]
        out.append({"staff_id": sid, "unit": g.unit.iloc[0], "shifts_14d": len(g), "max_consecutive_days": best, "double_shifts": doubles,
                    "night_shifts": nights, "ot_hours_14d": round(ot, 1), "flag": bool(reasons), "reasons": "; ".join(reasons), "synthetic": True})
    return pd.DataFrame(out).sort_values(["flag", "ot_hours_14d"], ascending=False).reset_index(drop=True)
