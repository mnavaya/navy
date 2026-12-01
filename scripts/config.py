
from __future__ import annotations
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
import numpy as np

TZ = ZoneInfo("America/Chicago")
OUT = Path("/workspace/hospital-ops")
SEED = 20261107
SNAPSHOT = datetime(2026, 11, 7, 7, 0, 0, tzinfo=TZ)
HISTORY_START = datetime(2026, 8, 20, 0, 0, 0, tzinfo=TZ)
rng = np.random.default_rng(SEED)

WARD_SPECS = [
    ("W-ICU", "ICU", "ICU", "Critical Care", "icu", 12, "none", "ventilator;telemetry", "any"),
    ("W-HDU", "HDU", "HDU/Stepdown", "Critical Care", "hdu", 16, "none", "telemetry", "any"),
    ("W-ISO", "ISO", "Isolation", "Isolation", "ward", 8, "negative_pressure", "", "any"),
    ("W-OBS", "OBS", "Observation", "Emergency", "observation", 16, "none", "telemetry", "any"),
    ("W-PED", "PED", "Pediatrics", "Pediatrics", "ward", 24, "none", "peds_crib", "any"),
    ("W-CAR", "CAR", "Cardiology/Telemetry", "Cardiology", "ward", 32, "none", "telemetry", "any"),
    ("W-ORT", "ORT", "Orthopedics", "Orthopedics", "ward", 28, "none", "", "any"),
    ("W-SUR", "SUR", "Surgical", "Surgery", "ward", 40, "none", "", "any"),
    ("W-MSA", "MSA", "MedSurg A", "Medicine", "ward", 87, "none", "", "any"),
    ("W-MSB", "MSB", "MedSurg B", "Medicine", "ward", 87, "none", "", "any"),
]
