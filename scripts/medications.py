
from __future__ import annotations
from datetime import datetime, timedelta
from config import rng, SNAPSHOT, HISTORY_START, WARD_SPECS
from util import choice

def build_medications():
    wards = [(w[0], w[2], w[5]) for w in WARD_SPECS]
    surg_dot = {
        datetime(2026, 8, 20).date(): 39, datetime(2026, 8, 21).date(): 41,
        datetime(2026, 8, 22).date(): 36, datetime(2026, 8, 23).date(): 37,
        datetime(2026, 8, 24).date(): 40, datetime(2026, 8, 25).date(): 41,
        datetime(2026, 8, 26).date(): 39, datetime(2026, 8, 27).date(): 40,
        datetime(2026, 8, 28).date(): 42, datetime(2026, 8, 29).date(): 38,
        datetime(2026, 8, 30).date(): 41, datetime(2026, 8, 31).date(): 40,
        datetime(2026, 9, 1).date(): 47, datetime(2026, 9, 2).date(): 44,
        datetime(2026, 9, 3).date(): 42, datetime(2026, 9, 4).date(): 41, datetime(2026, 9, 5).date(): 40,
        datetime(2026, 9, 6).date(): 39, datetime(2026, 9, 7).date(): 38,
        datetime(2026, 9, 8).date(): 37, datetime(2026, 9, 9).date(): 36,
        datetime(2026, 9, 10).date(): 36, datetime(2026, 9, 11).date(): 35,
        datetime(2026, 9, 12).date(): 34, datetime(2026, 9, 13).date(): 33, datetime(2026, 9, 14).date(): 32, datetime(2026, 9, 15).date(): 31, datetime(2026, 9, 16).date(): 30, datetime(2026, 9, 17).date(): 29, datetime(2026, 9, 18).date(): 28, datetime(2026, 9, 19).date(): 27, datetime(2026, 9, 20).date(): 26, datetime(2026, 9, 21).date(): 25, datetime(2026, 9, 22).date(): 24, datetime(2026, 9, 23).date(): 23, datetime(2026, 9, 24).date(): 22, datetime(2026, 9, 25).date(): 21, datetime(2026, 9, 26).date(): 20, datetime(2026, 9, 27).date(): 19, datetime(2026, 9, 28).date(): 18, datetime(2026, 9, 29).date(): 17, datetime(2026, 9, 30).date(): 16, datetime(2026, 10, 1).date(): 15, datetime(2026, 10, 2).date(): 14, datetime(2026, 10, 3).date(): 13, datetime(2026, 10, 4).date(): 12, datetime(2026, 10, 5).date(): 11, datetime(2026, 10, 6).date(): 10, datetime(2026, 10, 7).date(): 9, datetime(2026, 10, 8).date(): 8, datetime(2026, 10, 9).date(): 7, datetime(2026, 10, 10).date(): 6, datetime(2026, 10, 11).date(): 4, datetime(2026, 10, 12).date(): 4, datetime(2026, 10, 13).date(): 4, datetime(2026, 10, 14).date(): 4, datetime(2026, 10, 15).date(): 4, datetime(2026, 10, 16).date(): 4, datetime(2026, 10, 17).date(): 4, datetime(2026, 10, 18).date(): 4, datetime(2026, 10, 19).date(): 4, datetime(2026, 10, 20).date(): 4, datetime(2026, 10, 21).date(): 4, datetime(2026, 10, 22).date(): 4, datetime(2026, 10, 23).date(): 4, datetime(2026, 10, 24).date(): 4, datetime(2026, 10, 25).date(): 4, datetime(2026, 10, 26).date(): 4, datetime(2026, 10, 27).date(): 4, datetime(2026, 10, 28).date(): 4, datetime(2026, 10, 29).date(): 4, datetime(2026, 10, 30).date(): 4, datetime(2026, 10, 31).date(): 4, datetime(2026, 11, 1).date(): 4, datetime(2026, 11, 2).date(): 4, datetime(2026, 11, 3).date(): 4, datetime(2026, 11, 4).date(): 4, datetime(2026, 11, 5).date(): 4, datetime(2026, 11, 6).date(): 4, datetime(2026, 11, 7).date(): 4,
    }
    rates = {
        "W-ICU": 0.85, "W-HDU": 0.55, "W-ISO": 0.95, "W-OBS": 0.20, "W-PED": 0.30,
        "W-CAR": 0.35, "W-ORT": 0.45, "W-MSA": 0.42, "W-MSB": 0.44,
    }
    frac = {
        "W-ICU": 0.90, "W-HDU": 0.85, "W-ISO": 0.80, "W-OBS": 0.75, "W-PED": 0.38,
        "W-CAR": 0.90, "W-ORT": 0.78, "W-SUR": 0.86, "W-MSA": 0.93, "W-MSB": 0.93,
    }
    rows = []
    day = HISTORY_START.date()
    while day <= SNAPSHOT.date():
        for ward_id, name, nbeds in wards:
            census = nbeds * frac[ward_id]
            if ward_id == "W-SUR":
                dot = surg_dot[day]
            else:
                scale = 0.35 if day == SNAPSHOT.date() else 1.0
                dot = max(0, int(round(census * rates[ward_id] * scale + rng.normal(0, 1.2))))
            scale_h = 0.35 if day == SNAPSHOT.date() else 1.0
            high_alert = max(0, int(round(census * 0.35 * scale_h + rng.normal(0, 1))))
            stock = ""
            if ward_id == "W-SUR" and day == datetime(2026, 9, 1).date():
                stock = "iv_beta_lactam"
            elif ward_id == "W-MSA" and day == datetime(2026, 9, 10).date():
                stock = "heparin_vial"
            elif rng.random() < 0.04:
                stock = choice(["iv_fluid", "antiemetic", "heparin_vial", "insulin_pen"])
            var_c = 0
            if rng.random() < 0.06:
                var_c = 1
            if ward_id in ("W-MSA", "W-MSB") and day == datetime(2026, 9, 1).date() and rng.random() < 0.5:
                var_c = 1
            rows.append({
                "date": day.isoformat(),
                "ward_id": ward_id,
                "antibiotic_dot": dot,
                "high_alert_dispenses": high_alert,
                "stockout_flags": stock,
                "controlled_substance_variance_count": var_c,
            })
        day += timedelta(days=1)
    return rows
