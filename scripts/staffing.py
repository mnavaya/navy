
from __future__ import annotations
from datetime import datetime, timedelta
from config import rng, SNAPSHOT, HISTORY_START, TZ
from util import weekday

def build_staffing():
    units_24 = [
        ("ICU", 6, 2, 0.92), ("HDU/Stepdown", 5, 2, 0.88), ("Isolation", 3, 1, 0.80),
        ("Observation", 4, 2, 0.78), ("Pediatrics", 5, 2, 0.40), ("Cardiology/Telemetry", 7, 3, 0.90),
        ("Orthopedics", 6, 3, 0.78), ("Surgical", 8, 3, 0.86), ("MedSurg A", 10, 4, 0.94),
        ("MedSurg B", 10, 4, 0.94), ("ER", 12, 6, None), ("Casualty", 5, 3, None),
    ]
    opd_units = [
        ("OPD Medicine", 4, 2), ("OPD Surgery", 2, 1), ("OPD Pediatrics", 3, 2),
        ("OPD Orthopedics", 2, 1), ("OPD Cardiology", 2, 1),
    ]
    snap_c = {
        "ICU": 11, "HDU/Stepdown": 14, "Isolation": 6, "Observation": 12, "Pediatrics": 7,
        "Cardiology/Telemetry": 31, "Orthopedics": 20, "Surgical": 35, "MedSurg A": 81, "MedSurg B": 82,
    }
    beds_n = {
        "ICU": 12, "HDU/Stepdown": 16, "Isolation": 8, "Observation": 16, "Pediatrics": 24,
        "Cardiology/Telemetry": 32, "Orthopedics": 28, "Surgical": 40, "MedSurg A": 87, "MedSurg B": 87,
    }
    rows = []
    day = HISTORY_START.date()
    while day <= SNAPSHOT.date():
        ddt = datetime(day.year, day.month, day.day, tzinfo=TZ)
        is_surge_night = day == datetime(2026, 9, 1).date()
        is_today = day == SNAPSHOT.date()
        for shift in ("day", "evening", "night"):
            if is_today and shift in ("evening", "night"):
                continue
            for unit, brn, btech, occ in units_24:
                budgeted_rn, budgeted_tech = brn, btech
                if shift == "night":
                    budgeted_rn = max(2, brn - 2)
                    budgeted_tech = max(1, btech - 1)
                if shift == "evening":
                    budgeted_rn = max(2, brn - 1)
                actual_rn, actual_tech, sick = budgeted_rn, budgeted_tech, 0
                ot = float(max(0, rng.normal(1.2, 1.4)))
                if unit == "MedSurg B" and shift == "night" and is_surge_night:
                    actual_rn = budgeted_rn - 2
                    sick = 2
                    ot = 16.5
                elif unit == "MedSurg A" and shift == "night" and is_surge_night:
                    actual_rn = budgeted_rn - 1
                    sick = 1
                    ot = 9.0
                elif unit == "ER" and shift == "evening" and is_surge_night:
                    ot = 14.0
                    sick = 1
                elif unit == "ER" and shift == "night" and is_surge_night:
                    ot = 11.5
                    sick = 1
                elif unit == "MedSurg A" and shift == "night" and day == datetime(2026, 9, 10).date():
                    actual_rn = budgeted_rn - 1
                    sick = 1
                    ot = 5.8
                elif unit == "ER" and shift == "night" and day == datetime(2026, 9, 10).date():
                    ot = 5.2
                elif unit == "Observation" and shift == "night" and day == datetime(2026, 9, 10).date():
                    actual_rn = budgeted_rn - 1
                    sick = 1
                    ot = 4.4
                else:
                    if rng.random() < 0.08:
                        sick = 1
                        actual_rn = max(1, budgeted_rn - 1)
                        ot += 4
                    if rng.random() < 0.03:
                        sick += 1
                        actual_tech = max(1, budgeted_tech - 1)
                census = ""
                if occ is not None:
                    c = int(round(beds_n[unit] * occ + rng.normal(0, 1.2)))
                    if is_today and shift == "day":
                        c = snap_c[unit]
                    if unit == "MedSurg B" and shift == "night" and is_surge_night:
                        c = 82
                    census = max(0, c)
                rows.append({
                    "shift_date": day.isoformat(), "shift": shift, "unit": unit,
                    "budgeted_rn": budgeted_rn, "actual_rn": actual_rn,
                    "budgeted_tech": budgeted_tech, "actual_tech": actual_tech,
                    "census_at_shift_start": census, "hours_overtime": round(float(ot), 1),
                    "sick_calls": sick,
                })
            if shift == "day" and weekday(ddt):
                for unit, brn, btech in opd_units:
                    actual_rn, sick = brn, 0
                    ot = float(max(0, rng.normal(0.4, 0.8)))
                    if unit == "OPD Medicine" and is_today:
                        actual_rn = brn - 1
                        sick = 1
                    if unit == "OPD Medicine" and day == datetime(2026, 9, 1).date():
                        ot = 6.5
                    rows.append({
                        "shift_date": day.isoformat(), "shift": shift, "unit": unit,
                        "budgeted_rn": brn, "actual_rn": actual_rn,
                        "budgeted_tech": btech, "actual_tech": btech,
                        "census_at_shift_start": "", "hours_overtime": round(float(ot), 1),
                        "sick_calls": sick,
                    })
        day += timedelta(days=1)
    return rows
