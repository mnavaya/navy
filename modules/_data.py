from __future__ import annotations
from pathlib import Path
import pandas as pd
from .envconfig import env
ROOT = Path(env("DATA_ROOT") or Path(__file__).resolve().parent.parent)

def load(name: str, **kw) -> pd.DataFrame:
    return pd.read_csv(ROOT / name, **kw)

def ts(s):
    return pd.to_datetime(s, utc=True, format="ISO8601", errors="coerce")

def as_of() -> pd.Timestamp:
    w = load("wait_times.csv", usecols=["ts_hour"])
    return ts(w.ts_hour).max()

def current_inpatients() -> pd.DataFrame:
    """Encounters currently in a bed, joined to bed/ward via the last occupy event."""
    e = load("patients_encounters.csv")
    e = e[e.current_status == "admitted_in_bed"].copy()
    ev = load("bed_occupancy_events.csv")
    occ = ev[ev.event_type == "occupy"].assign(t=lambda d: ts(d.ts)).sort_values("t").drop_duplicates("encounter_id", keep="last")
    beds = load("beds.csv")[["bed_id", "ward_id", "ward_name"]]
    e = e.merge(occ[["encounter_id", "bed_id", "t"]].rename(columns={"t": "bed_ts"}), on="encounter_id", how="left").merge(beds, on="bed_id", how="left")
    e["admit_ts"] = ts(e.admit_decision_ts).fillna(ts(e.arrival_ts))
    return e
