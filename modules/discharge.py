"""Operational expected discharge dates (LOS benchmarks by ward x level of care). Not a clinical prediction."""
from __future__ import annotations
import pandas as pd
from ._data import load, ts, as_of, current_inpatients

def _hist() -> pd.DataFrame:
    e = load("patients_encounters.csv")
    e = e[(e.encounter_type == "inpatient") & (e.current_status == "discharged")].copy()
    ev = load("bed_occupancy_events.csv"); occ = ev[ev.event_type == "occupy"].drop_duplicates("encounter_id", keep="last")
    e = e.merge(occ[["encounter_id", "bed_id"]], on="encounter_id", how="left").merge(load("beds.csv")[["bed_id", "ward_id"]], on="bed_id", how="left")
    e["admit"] = ts(e.admit_decision_ts).fillna(ts(e.arrival_ts)); e["dis"] = ts(e.disposition_ts)
    e["los_h"] = (e.dis - e.admit).dt.total_seconds() / 3600
    return e[e.los_h > 0]

def los_benchmarks() -> pd.DataFrame:
    h = _hist()
    return h.groupby(["ward_id", "required_level_of_care"]).los_h.agg(n="count", median_h="median", p90_h=lambda s: s.quantile(.9)).reset_index().round(1)

def expected_discharges() -> pd.DataFrame:
    cur = current_inpatients(); b = los_benchmarks(); h = _hist()
    ward_med = h.groupby("ward_id").los_h.median(); glob = h.los_h.median()
    cur = cur.merge(b, on=["ward_id", "required_level_of_care"], how="left")
    cur["median_h"] = cur.median_h.where(cur.n >= 10).fillna(cur.ward_id.map(ward_med)).fillna(glob)
    cur["p90_h"] = cur.p90_h.fillna(cur.median_h * 2)
    t = as_of()
    cur["los_so_far_h"] = ((t - cur.admit_ts).dt.total_seconds() / 3600).round(1)
    cur["expected_discharge_ts"] = (cur.admit_ts + pd.to_timedelta(cur.median_h, unit="h")).clip(lower=t)
    cur["expected_discharge_date"] = cur.expected_discharge_ts.dt.tz_convert("America/Chicago").dt.date
    cur["los_outlier"] = cur.los_so_far_h > cur.p90_h
    cur["excess_days"] = ((cur.los_so_far_h - cur.median_h).clip(lower=0) / 24).round(1)
    return cur[["encounter_id", "patient_id", "ward_id", "bed_id", "required_level_of_care", "los_so_far_h", "median_h", "p90_h",
                "expected_discharge_ts", "expected_discharge_date", "los_outlier", "excess_days"]]

def discharge_before_noon(days: int = 120) -> pd.DataFrame:
    h = _hist(); t = as_of(); h = h[h.dis > t - pd.Timedelta(days=days)]
    loc = h.dis.dt.tz_convert("America/Chicago"); h["before_noon"] = loc.dt.hour < 12
    out = h.groupby("ward_id").before_noon.agg(discharges="count", dbn_rate="mean").reset_index()
    out.loc[len(out)] = ["ALL", len(h), h.before_noon.mean()]
    out["dbn_rate"] = (100 * out.dbn_rate).round(1); return out

def avoidable_day_list() -> pd.DataFrame:
    """Current inpatients beyond the ward/LOC 90th-percentile LOS — candidates for a barrier review (operational)."""
    d = expected_discharges(); return d[d.los_outlier].sort_values("excess_days", ascending=False).reset_index(drop=True)
