
from __future__ import annotations
from config import WARD_SPECS

def build_beds():
    beds = []
    for ward_id, code, name, dept, level, n, iso_def, eq_def, sex in WARD_SPECS:
        for i in range(1, n + 1):
            iso, eq, sex_c = iso_def, eq_def, sex
            if code == "ICU":
                eq = "ventilator;telemetry"
                if i <= 3:
                    iso = "airborne"
                    eq = "ventilator;telemetry;dialysis"
                elif i <= 5:
                    iso = "droplet"
            elif code == "HDU":
                eq = "telemetry"
                if i <= 2:
                    eq = "ventilator;telemetry"
                if i <= 3:
                    iso = "droplet"
                if i == 16:
                    eq = "telemetry;bariatric"
            elif code == "ISO":
                iso = "negative_pressure"
                if i <= 4:
                    eq = "telemetry"
                else:
                    eq = ""
                if i == 1:
                    eq = "telemetry;dialysis"
            elif code == "OBS":
                eq = "telemetry"
                if i <= 2:
                    iso = "contact"
            elif code == "PED":
                eq = "peds_crib"
                if i <= 8:
                    eq = "peds_crib;telemetry"
                if i <= 2:
                    iso = "droplet"
            elif code == "CAR":
                eq = "telemetry"
                if i <= 4:
                    iso = "contact"
                if i <= 2:
                    eq = "telemetry;bariatric"
            elif code == "ORT":
                eq = ""
                if i <= 6:
                    eq = "telemetry"
                if i <= 3:
                    eq = "bariatric"
                if 7 <= i <= 8:
                    iso = "contact"
            elif code == "SUR":
                eq = ""
                if i <= 8:
                    eq = "telemetry"
                if i <= 2:
                    iso = "contact"
                if i == 10:
                    eq = "bariatric"
            elif code in ("MSA", "MSB"):
                eq = ""
                if i <= 18:
                    eq = "telemetry"
                if i <= 4:
                    iso = "contact"
                if 19 <= i <= 22:
                    eq = "bariatric"
                if i <= 2:
                    eq = "telemetry;dialysis"
                if 23 <= i <= 26:
                    iso = "droplet"
                    eq = ""
                if 80 <= i <= 83:
                    sex_c = "male"
                if 84 <= i <= 87:
                    sex_c = "female"
            beds.append({
                "bed_id": f"BED-{code}-{i:02d}",
                "ward_id": ward_id,
                "ward_name": name,
                "department": dept,
                "level_of_care": level,
                "isolation_capable": iso,
                "equipment_flags": eq,
                "sex_cohorting": sex_c,
                "status": "occupied",
                "last_status_change_ts": "",
                "_code": code,
                "_idx": i,
            })
    by_id = {b["bed_id"]: b for b in beds}

    def S(bed_id, status):
        by_id[bed_id]["status"] = status

    # Friday 11 Sep 07:00 — evolved from Wed 9 Sep:
    # Wed auto-reserves (SUR-38, CAR-32, MSA-40, MSB-40, MSB-55) and high-risk
    # ICU-12 / HDU-16 landed; those patients are in beds. ISO-04 (telemetry)
    # vacated overnight so ONE droplet+telemetry path opened. CAR has no empty
    # bed (32 occupied). MSA-70 still blocked. Cleaning lag persists.
    for i in range(1, 12):
        S(f"BED-ICU-{i:02d}", "occupied")
    S("BED-ICU-12", "available")
    for i in range(1, 15):
        S(f"BED-HDU-{i:02d}", "occupied")
    S("BED-HDU-15", "cleaning")
    S("BED-HDU-16", "available")
    for i in range(1, 4):
        S(f"BED-ISO-{i:02d}", "occupied")
    S("BED-ISO-04", "available")  # telemetry + negative pressure
    for i in range(5, 8):
        S(f"BED-ISO-{i:02d}", "occupied")
    S("BED-ISO-08", "available")  # negative pressure, no telemetry
    for i in range(1, 13):
        S(f"BED-OBS-{i:02d}", "occupied")
    S("BED-OBS-13", "cleaning")
    S("BED-OBS-14", "cleaning")
    S("BED-OBS-15", "available")
    S("BED-OBS-16", "available")
    for i in range(1, 8):
        S(f"BED-PED-{i:02d}", "occupied")
    S("BED-PED-08", "cleaning")
    for i in range(9, 25):
        S(f"BED-PED-{i:02d}", "available")
    for i in range(1, 32):
        S(f"BED-CAR-{i:02d}", "occupied")
    S("BED-CAR-32", "cleaning")
    for i in range(1, 21):
        S(f"BED-ORT-{i:02d}", "occupied")
    S("BED-ORT-21", "cleaning")
    S("BED-ORT-22", "cleaning")
    for i in range(23, 29):
        S(f"BED-ORT-{i:02d}", "available")
    for i in range(1, 35):
        S(f"BED-SUR-{i:02d}", "occupied")
    S("BED-SUR-35", "available")
    S("BED-SUR-36", "cleaning")
    S("BED-SUR-37", "cleaning")
    S("BED-SUR-38", "occupied")  # Wed trauma auto-reserve landed
    S("BED-SUR-39", "available")
    S("BED-SUR-40", "available")
    for i in range(1, 88):
        S(f"BED-MSA-{i:02d}", "occupied")
    S("BED-MSA-17", "available")  # telemetry
    S("BED-MSA-40", "available")
    S("BED-MSA-50", "cleaning")
    S("BED-MSA-51", "cleaning")
    S("BED-MSA-52", "cleaning")
    S("BED-MSA-70", "blocked_maintenance")
    for i in range(1, 88):
        S(f"BED-MSB-{i:02d}", "occupied")
    S("BED-MSB-40", "available")
    S("BED-MSB-55", "available")
    S("BED-MSB-60", "cleaning")
    S("BED-MSB-61", "cleaning")
    S("BED-MSB-62", "cleaning")

    assert len(beds) == 350
    occ = sum(1 for b in beds if b["status"] == "occupied")
    assert occ == 299, occ
    msa = sum(1 for b in beds if b["ward_id"] in ("W-MSA", "W-MSB") and b["status"] == "occupied")
    assert msa == 163, msa
    icu = sum(1 for b in beds if b["ward_id"] == "W-ICU" and b["status"] == "occupied")
    assert icu == 11, icu
    iso_occ = sum(1 for b in beds if b["ward_id"] == "W-ISO" and b["status"] == "occupied")
    assert iso_occ == 6, iso_occ
    return beds
