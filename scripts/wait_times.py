
from __future__ import annotations
from collections import defaultdict
from datetime import datetime, timedelta
import numpy as np
from config import rng, SNAPSHOT, HISTORY_START
from util import ts, parse_ts, weekday
from encounters import encounters

def _median(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return ""
    return round(float(np.median(xs)), 1)

def build_wait_times():
    opd_areas = {
        "Medicine": "opd_medicine", "Surgery": "opd_surgery", "Pediatrics": "opd_pediatrics",
        "Orthopedics": "opd_orthopedics", "Cardiology": "opd_cardiology",
    }
    buckets = defaultdict(lambda: {"arrivals": 0, "lwbs": 0, "dtp": [], "dtd": [], "board_min": []})

    def area_for(enc):
        if enc["source"] == "er" or enc["encounter_type"] == "ed_visit":
            return "er"
        if enc["source"] == "casualty" or enc["encounter_type"] == "casualty_visit":
            return "casualty"
        if enc["encounter_type"] == "opd_visit":
            return opd_areas.get(enc["target_department"], "opd_medicine")
        return None

    def hour_floor(dt):
        return dt.replace(minute=0, second=0, microsecond=0)

    er_open, cas_open, board_open = [], [], []
    for enc in encounters:
        arr = parse_ts(enc["arrival_ts"])
        if arr is None:
            continue
        dispo = parse_ts(enc["disposition_ts"]) or SNAPSHOT
        if HISTORY_START <= arr <= SNAPSHOT:
            area = area_for(enc)
            if area is not None:
                key = (ts(hour_floor(arr)), area)
                buckets[key]["arrivals"] += 1
                dtd = (dispo - arr).total_seconds() / 60.0
                if enc["current_status"] == "left_without_being_seen":
                    buckets[key]["lwbs"] += 1
                    buckets[key]["dtp"].append(dtd)
                else:
                    if area == "casualty" and (arr.hour >= 23 or arr.hour < 7):
                        dtp = float(np.clip(rng.normal(18, 4.5), 6, 36))
                    elif area == "er":
                        surge = arr.date() == datetime(2026, 9, 1).date() and arr.hour >= 16
                        if surge:
                            dtp = float(np.clip(rng.normal(44, 9), 20, 90))
                        elif arr.date() == datetime(2026, 9, 2).date():
                            dtp = float(np.clip(rng.normal(42, 7), 22, 80))
                        elif arr.date() == SNAPSHOT.date() and arr.hour < 7:
                            dtp = float(np.clip(rng.normal(40, 7), 20, 75))
                        elif arr.hour < 7:
                            dtp = float(np.clip(rng.normal(28, 8), 10, 60))
                        else:
                            dtp = float(np.clip(rng.normal(19, 7), 4, 50))
                    else:
                        dtp = float(np.clip(dtd * 0.45, 0, 80))
                    buckets[key]["dtp"].append(dtp)
                    buckets[key]["dtd"].append(max(dtd, dtp + 5))
        if enc["source"] == "er" or enc["encounter_type"] == "ed_visit" or (
            enc["encounter_type"] == "inpatient" and enc["source"] == "er" and not enc["disposition_ts"]
        ):
            er_open.append((arr, dispo, enc))
        if enc["source"] == "casualty" or enc["encounter_type"] == "casualty_visit":
            cas_open.append((arr, dispo, enc))
        if enc["boarding_start_ts"] and enc["source"] == "er":
            bs = parse_ts(enc["boarding_start_ts"])
            board_open.append((bs, dispo, enc))

    hours = []
    t = HISTORY_START
    while t <= SNAPSHOT:
        hours.append(t)
        t += timedelta(hours=1)

    rows = []
    all_areas = ["er", "casualty", "opd_medicine", "opd_surgery", "opd_pediatrics", "opd_orthopedics", "opd_cardiology"]
    for h in hours:
        for area in all_areas:
            key = (ts(h), area)
            b = buckets[key]
            q = 0
            boarding = 0
            board_mins = list(b["board_min"])
            if area == "er":
                q = sum(
                    1 for a, d, e in er_open
                    if a and a <= h < d
                    and (e["encounter_type"] == "ed_visit" or e["current_status"] in ("in_er_treatment", "waiting_for_bed"))
                )
                boarding = sum(1 for a, d, e in board_open if a and a <= h < d)
                if h == SNAPSHOT:
                    boarding = sum(1 for e in encounters if e["current_status"] == "waiting_for_bed")
                    b["dtp"] = (b["dtp"] or []) + [40, 39, 42, 38, 41, 43, 37]
                    board_mins = []
                    for enc in encounters:
                        if enc["current_status"] == "waiting_for_bed" and enc["boarding_start_ts"]:
                            bs = parse_ts(enc["boarding_start_ts"])
                            board_mins.append((SNAPSHOT - bs).total_seconds() / 60.0)
            elif area == "casualty":
                q = sum(1 for a, d, e in cas_open if a and a <= h < d)
                if h == SNAPSHOT:
                    extra = [18, 17, 19, 18]
                    b["dtp"] = (b["dtp"] or [18, 16, 19, 21, 17, 15, 20]) + extra
            else:
                q = max(0, int(rng.normal(6 if "medicine" in area else 3, 2))) if weekday(h) and 8 <= h.hour <= 16 else 0
            rows.append({
                "ts_hour": ts(h), "area": area, "arrivals": b["arrivals"], "lwbs": b["lwbs"],
                "median_door_to_provider_min": _median(b["dtp"]),
                "median_door_to_disposition_min": _median(b["dtd"]),
                "patients_in_queue": q,
                "patients_boarding": boarding if area == "er" else 0,
                "median_boarding_min": _median(board_mins) if area == "er" else "",
            })
    return rows
