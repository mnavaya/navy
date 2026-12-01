"""Display timestamps in America/Chicago (user timezone)."""
from __future__ import annotations
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd

TZ = ZoneInfo("America/Chicago")


def to_chicago(val) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    try:
        ts = pd.Timestamp(val)
    except Exception:
        return str(val)
    if ts is pd.NaT or pd.isna(ts):
        return ""
    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    return ts.tz_convert(TZ).strftime("%Y-%m-%d %H:%M %Z")


def df_chicago(df: pd.DataFrame, cols: list[str] | None = None) -> pd.DataFrame:
    if df is None or df.empty:
        return df
    out = df.copy()
    candidates = cols or [c for c in out.columns if c.endswith("_ts") or c in ("ts", "t", "as_of", "expected_discharge_ts")]
    for c in candidates:
        if c in out.columns:
            out[c] = out[c].map(to_chicago)
    return out
