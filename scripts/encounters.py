
from __future__ import annotations
from datetime import datetime, timedelta
import numpy as np
from config import rng, SNAPSHOT, HISTORY_START, TZ
from util import hid, ts, choice, randint, clip_age, iso_covers

COMPLAINTS = ["chest_pain", "resp_distress", "trauma", "abd_pain", "psych", "other"]
SEXES = ["M", "F", "U"]
SEX_P = [0.485, 0.505, 0.010]

encounters = []
events = []
patient_seq = 0
encounter_seq = 0
event_seq = 0
patient_pool = []


def sample_age(kind: str) -> int:
    if kind == "peds":
        return clip_age(int(np.clip(rng.beta(1.4, 3.0) * 17, 0, 17)))
    if kind == "geri":
        return clip_age(int(np.clip(rng.normal(74, 10), 55, 96)))
    if kind == "adult":
        return clip_age(int(np.clip(rng.normal(52, 18), 18, 96)))
    if kind == "icu":
        return clip_age(int(np.clip(rng.normal(66, 14), 22, 96)))
    return clip_age(int(np.clip(rng.normal(48, 22), 0, 96)))


def sample_sex() -> str:
    return choice(SEXES, SEX_P)


def typical_los_hours(level: str, dept: str) -> float:
    if level == "icu":
        return float(np.clip(rng.lognormal(4.2, 0.45), 24, 240))
    if level == "hdu":
        return float(np.clip(rng.lognormal(3.9, 0.4), 18, 180))
    if level == "observation":
        return float(np.clip(rng.lognormal(3.0, 0.35), 8, 36))
    if dept == "Pediatrics":
        return float(np.clip(rng.lognormal(3.5, 0.4), 12, 96))
    if dept == "Orthopedics":
        return float(np.clip(rng.lognormal(4.1, 0.4), 24, 168))
    if dept == "Surgery":
        return float(np.clip(rng.lognormal(4.0, 0.4), 20, 168))
    return float(np.clip(rng.lognormal(3.85, 0.42), 18, 168))


def clean_minutes() -> int:
    return int(np.clip(rng.normal(55, 12), 30, 110))


def source_for_dept(dept: str) -> str:
    if dept == "Pediatrics":
        return choice(["er", "opd", "direct_admit"], [0.55, 0.30, 0.15])
    if dept in ("Surgery", "Orthopedics"):
        return choice(["er", "casualty", "opd", "direct_admit"], [0.45, 0.15, 0.25, 0.15])
    if dept == "Emergency":
        return "er"
    return choice(["er", "casualty", "opd", "direct_admit"], [0.70, 0.08, 0.12, 0.10])


def complaint_for(dept: str, level: str, surge=False) -> str:
    if dept == "Cardiology":
        return choice(["chest_pain", "other", "resp_distress"], [0.62, 0.22, 0.16])
    if dept == "Orthopedics":
        return choice(["trauma", "other", "abd_pain"], [0.70, 0.22, 0.08])
    if dept == "Surgery":
        return choice(["trauma", "abd_pain", "other"], [0.40, 0.38, 0.22])
    if dept == "Pediatrics":
        return choice(["resp_distress", "other", "abd_pain", "trauma"], [0.35, 0.35, 0.18, 0.12])
    if dept == "Isolation":
        return choice(["resp_distress", "other", "chest_pain"], [0.55, 0.35, 0.10])
    if level == "icu":
        if surge:
            return choice(["resp_distress", "chest_pain", "other", "trauma"], [0.45, 0.35, 0.12, 0.08])
        return choice(["resp_distress", "chest_pain", "other", "trauma", "abd_pain"], [0.32, 0.28, 0.18, 0.12, 0.10])
    if surge:
        return choice(["resp_distress", "chest_pain", "abd_pain", "other", "trauma", "psych"], [0.34, 0.30, 0.12, 0.12, 0.07, 0.05])
    return choice(COMPLAINTS, [0.16, 0.18, 0.14, 0.18, 0.08, 0.26])


def esi_for(complaint: str, level: str) -> int:
    if level == "icu":
        return choice([1, 2], [0.25, 0.75])
    if level == "hdu":
        return choice([2, 3], [0.55, 0.45])
    if complaint in ("chest_pain", "resp_distress"):
        return choice([2, 3, 4], [0.35, 0.50, 0.15])
    if complaint == "trauma":
        return choice([2, 3, 4], [0.20, 0.50, 0.30])
    if complaint == "psych":
        return choice([3, 4, 5], [0.40, 0.45, 0.15])
    return choice([3, 4, 5], [0.45, 0.40, 0.15])


def req_iso_from_bed(bed) -> str:
    iso = bed["isolation_capable"]
    if iso == "none":
        return "none"
    if iso == "negative_pressure":
        return choice(["droplet", "airborne", "negative_pressure"], [0.45, 0.25, 0.30])
    if iso == "airborne":
        return choice(["airborne", "droplet"], [0.6, 0.4])
    if iso == "droplet":
        return "droplet"
    if iso == "contact":
        return "contact"
    return "none"


def req_eq_from_bed(bed, age: int) -> str:
    flags = [f for f in bed["equipment_flags"].split(";") if f]
    need = []
    for f in flags:
        if f == "peds_crib" and age < 3:
            need.append(f)
        elif f == "peds_crib":
            continue
        elif f == "ventilator" and bed["level_of_care"] == "icu":
            need.append(f)
        elif f == "telemetry":
            if bed["department"] in ("Cardiology", "Critical Care", "Emergency") or rng.random() < 0.7:
                need.append(f)
        elif f == "dialysis" and rng.random() < 0.85:
            need.append(f)
        elif f == "bariatric" and rng.random() < 0.8:
            need.append(f)
    return ";".join(need)


def new_patient(age=None, sex=None, kind="adult"):
    global patient_seq
    if patient_pool and rng.random() < 0.12:
        pid, prev_age, prev_sex = choice(patient_pool)
        return pid, prev_age, prev_sex
    patient_seq += 1
    age = clip_age(age if age is not None else sample_age(kind))
    sex = sex or sample_sex()
    pid = hid("PAT", patient_seq, age, sex)
    patient_pool.append((pid, age, sex))
    return pid, age, sex


def new_encounter_id(*parts):
    global encounter_seq
    encounter_seq += 1
    return hid("ENC", encounter_seq, *parts)


def new_event_id(*parts):
    global event_seq
    event_seq += 1
    return hid("EVT", event_seq, *parts)


def actor_for_event(etype):
    if etype in ("occupy", "allocate", "reserve"):
        return choice(["bed_manager", "charge_rn", "house_supervisor"], [0.45, 0.35, 0.20])
    if etype in ("vacate", "clean_start", "clean_end"):
        return choice(["charge_rn", "system"], [0.55, 0.45])
    if etype in ("block", "unblock"):
        return choice(["house_supervisor", "bed_manager"], [0.6, 0.4])
    return "system"


def add_event(t, bed_id, encounter_id, etype, actor):
    events.append({
        "event_id": new_event_id(t, bed_id, etype),
        "ts": ts(t),
        "bed_id": bed_id,
        "encounter_id": encounter_id or "",
        "event_type": etype,
        "actor_role": actor,
    })


def add_enc(**kwargs):
    row = {
        "encounter_id": kwargs["encounter_id"],
        "patient_id": kwargs["patient_id"],
        "age": kwargs["age"],
        "sex": kwargs["sex"],
        "source": kwargs["source"],
        "arrival_ts": ts(kwargs["arrival_ts"]),
        "disposition_ts": ts(kwargs.get("disposition_ts")),
        "encounter_type": kwargs["encounter_type"],
        "esi_or_priority": kwargs.get("esi_or_priority", "") if kwargs.get("esi_or_priority", "") is not None else "",
        "chief_complaint_category": kwargs["chief_complaint_category"],
        "required_level_of_care": kwargs.get("required_level_of_care", ""),
        "required_isolation": kwargs.get("required_isolation", "none"),
        "required_equipment": kwargs.get("required_equipment", ""),
        "target_department": kwargs.get("target_department", ""),
        "admit_decision_ts": ts(kwargs.get("admit_decision_ts")),
        "boarding_start_ts": ts(kwargs.get("boarding_start_ts")),
        "current_status": kwargs["current_status"],
    }
    encounters.append(row)
    return row



def simulate_bed_history(beds):
    current_occ = {}
    for bed in beds:
        bid = bed["bed_id"]
        final = bed["status"]
        level = bed["level_of_care"]
        dept = bed["department"]
        code = bed["_code"]
        start_occ_p = {
            "ICU": 0.90, "HDU": 0.85, "ISO": 0.75, "OBS": 0.70, "PED": 0.45,
            "CAR": 0.88, "ORT": 0.75, "SUR": 0.82, "MSA": 0.90, "MSB": 0.90,
        }[code]

        if final == "occupied":
            los_now = typical_los_hours(level, dept)
            current_admit = SNAPSHOT - timedelta(hours=float(np.clip(rng.uniform(0.35, 0.95) * los_now, 4, los_now)))
            if current_admit < HISTORY_START + timedelta(hours=6):
                current_admit = HISTORY_START + timedelta(minutes=randint(20, 180))
            terminal_start = current_admit
        elif final == "cleaning":
            terminal_start = SNAPSHOT - timedelta(minutes=randint(15, 70))
        elif final == "blocked_maintenance":
            terminal_start = SNAPSHOT - timedelta(hours=float(rng.uniform(8, 60)))
        else:
            terminal_start = SNAPSHOT - timedelta(minutes=randint(40, 420))

        def make_inpatient(arrive, dispo, status, in_this_bed=True):
            kind = "peds" if dept == "Pediatrics" else ("icu" if level == "icu" else "adult")
            if dept == "Pediatrics":
                age = sample_age("peds")
            elif level == "icu":
                age = sample_age("icu")
            else:
                age = sample_age("geri") if rng.random() < 0.42 else sample_age("adult")
                if age < 18:
                    age = randint(18, 40)
            sex = sample_sex()
            if bed["sex_cohorting"] == "male":
                sex = "M"
            elif bed["sex_cohorting"] == "female":
                sex = "F"
            pid, age, sex = new_patient(age=age, sex=sex, kind=kind)
            eid = new_encounter_id(bid, arrive)
            surge = arrive.date() == datetime(2026, 9, 1).date() and arrive.hour >= 16
            complaint = complaint_for(dept, level, surge=surge)
            src = source_for_dept(dept)
            esi = esi_for(complaint, level) if src in ("er", "casualty") else ""
            req_iso = req_iso_from_bed(bed) if in_this_bed else "none"
            if not iso_covers(bed["isolation_capable"], req_iso):
                req_iso = "none" if bed["isolation_capable"] == "none" else bed["isolation_capable"]
            req_eq = req_eq_from_bed(bed, age) if in_this_bed else ""
            admit_t = arrive + timedelta(minutes=randint(20, 140) if src == "er" else randint(5, 40))
            if admit_t > (dispo or SNAPSHOT):
                admit_t = arrive + timedelta(minutes=10)
            board_t = admit_t + timedelta(minutes=randint(10, 90) if src == "er" else 0)
            if board_t > (dispo or SNAPSHOT):
                board_t = admit_t
            add_enc(
                encounter_id=eid, patient_id=pid, age=age, sex=sex, source=src,
                arrival_ts=arrive, disposition_ts=dispo, encounter_type="inpatient",
                esi_or_priority=esi, chief_complaint_category=complaint,
                required_level_of_care=level, required_isolation=req_iso,
                required_equipment=req_eq, target_department=dept,
                admit_decision_ts=admit_t,
                boarding_start_ts=board_t if src == "er" else None,
                current_status=status,
            )
            return eid

        cursor = HISTORY_START + timedelta(minutes=randint(0, 180))
        guard = 0
        while cursor < terminal_start - timedelta(hours=3) and guard < 12:
            guard += 1
            los_h = typical_los_hours(level, dept)
            if rng.random() < 0.18:
                cursor += timedelta(hours=float(rng.uniform(0.5, 6)))
                if cursor >= terminal_start - timedelta(hours=2):
                    break
            admit_t = cursor
            dispo_t = admit_t + timedelta(hours=los_h)
            if dispo_t > terminal_start - timedelta(minutes=40):
                dispo_t = terminal_start - timedelta(minutes=randint(40, 90))
                if dispo_t <= admit_t + timedelta(hours=4):
                    break
            arrive = admit_t - timedelta(minutes=randint(30, 180))
            eid = make_inpatient(arrive, dispo_t, "discharged", in_this_bed=True)
            occupy_t = max(admit_t, HISTORY_START)
            add_event(occupy_t, bid, eid, "occupy", actor_for_event("occupy"))
            add_event(dispo_t, bid, eid, "vacate", actor_for_event("vacate"))
            cs = dispo_t + timedelta(minutes=randint(2, 12))
            add_event(cs, bid, eid, "clean_start", "charge_rn")
            ce = cs + timedelta(minutes=clean_minutes())
            if ce >= terminal_start:
                ce = terminal_start - timedelta(minutes=5)
            if ce > cs:
                add_event(ce, bid, eid, "clean_end", "system")
            cursor = ce + timedelta(minutes=randint(0, 50))
            if dispo_t >= terminal_start - timedelta(hours=2):
                break

        if final == "occupied":
            arrive = terminal_start - timedelta(minutes=randint(40, 200))
            eid = make_inpatient(arrive, None, "admitted_in_bed", in_this_bed=True)
            add_event(max(terminal_start, HISTORY_START), bid, eid, "occupy", actor_for_event("occupy"))
            bed["last_status_change_ts"] = ts(max(terminal_start, HISTORY_START))
            current_occ[bid] = eid
        elif final == "cleaning":
            los_h = typical_los_hours(level, dept)
            vacate_t = terminal_start
            admit_t = vacate_t - timedelta(hours=los_h)
            if admit_t < HISTORY_START:
                admit_t = HISTORY_START + timedelta(minutes=randint(30, 240))
            arrive = admit_t - timedelta(minutes=randint(30, 160))
            eid = make_inpatient(arrive, vacate_t, "discharged", in_this_bed=True)
            add_event(max(admit_t, HISTORY_START), bid, eid, "occupy", actor_for_event("occupy"))
            add_event(vacate_t, bid, eid, "vacate", actor_for_event("vacate"))
            cs = vacate_t + timedelta(minutes=randint(3, 10))
            add_event(cs, bid, eid, "clean_start", "charge_rn")
            bed["last_status_change_ts"] = ts(cs)
        elif final == "blocked_maintenance":
            block_t = terminal_start
            los_h = typical_los_hours(level, dept)
            vacate_t = block_t - timedelta(hours=float(rng.uniform(1, 8)))
            admit_t = vacate_t - timedelta(hours=los_h)
            if admit_t < HISTORY_START - timedelta(days=2):
                admit_t = HISTORY_START + timedelta(minutes=60)
            if vacate_t > admit_t + timedelta(hours=6):
                arrive = admit_t - timedelta(minutes=randint(20, 120))
                eid = make_inpatient(arrive, vacate_t, "discharged", in_this_bed=True)
                add_event(max(admit_t, HISTORY_START), bid, eid, "occupy", actor_for_event("occupy"))
                add_event(vacate_t, bid, eid, "vacate", actor_for_event("vacate"))
                cs = vacate_t + timedelta(minutes=5)
                add_event(cs, bid, eid, "clean_start", "charge_rn")
                ce = cs + timedelta(minutes=clean_minutes())
                add_event(ce, bid, eid, "clean_end", "system")
            add_event(block_t, bid, "", "block", "house_supervisor")
            bed["last_status_change_ts"] = ts(block_t)
        else:
            clean_end = terminal_start
            los_h = typical_los_hours(level, dept)
            vacate_t = clean_end - timedelta(minutes=clean_minutes() + randint(5, 20))
            admit_t = vacate_t - timedelta(hours=los_h)
            if admit_t < HISTORY_START - timedelta(days=3):
                admit_t = HISTORY_START + timedelta(minutes=90)
            if vacate_t > admit_t + timedelta(hours=4):
                arrive = admit_t - timedelta(minutes=randint(20, 150))
                eid = make_inpatient(arrive, vacate_t, "discharged", in_this_bed=True)
                add_event(max(admit_t, HISTORY_START), bid, eid, "occupy", actor_for_event("occupy"))
                add_event(vacate_t, bid, eid, "vacate", actor_for_event("vacate"))
                cs = vacate_t + timedelta(minutes=randint(3, 12))
                add_event(cs, bid, eid, "clean_start", "charge_rn")
                add_event(clean_end, bid, eid, "clean_end", "system")
            bed["last_status_change_ts"] = ts(clean_end)
    return current_occ


def add_boarders():
    # Friday 11 Sep boarders: Wed's 5 auto-reserves + ICU/HDU holds landed.
    # Residual mismatch: 2nd ICU-capable still unmatched; droplet+telemetry
    # eased (ISO-04 telemetry isolation now open) but one still unmatched;
    # cardiology has no empty home bed. New overnight boarders replaced the rest.
    spec = [
        (8.0, 69, "F", 2, "resp_distress", "icu", "none", "ventilator;telemetry", "Critical Care"),
        (4.9, 73, "M", 2, "chest_pain", "icu", "none", "ventilator;telemetry", "Critical Care"),
        (6.2, 75, "M", 3, "chest_pain", "ward", "none", "telemetry", "Cardiology"),
        (5.5, 61, "F", 3, "resp_distress", "ward", "droplet", "telemetry", "Medicine"),
        (3.8, 57, "M", 3, "resp_distress", "ward", "droplet", "telemetry", "Medicine"),
        (3.4, 54, "F", 3, "abd_pain", "ward", "none", "", "Medicine"),
        (3.1, 78, "M", 2, "resp_distress", "hdu", "none", "telemetry", "Critical Care"),
        (2.6, 82, "F", 3, "other", "ward", "none", "", "Medicine"),
        (2.2, 47, "M", 2, "trauma", "ward", "none", "", "Surgery"),
        (1.5, 66, "M", 3, "abd_pain", "ward", "none", "", "Medicine"),
    ]
    boarders = []
    for i, (hrs, age, sex, esi, cc, loc, iso, eq, dept) in enumerate(spec):
        board_start = SNAPSHOT - timedelta(hours=hrs)
        admit_dec = board_start - timedelta(minutes=randint(8, 25))
        arrive = admit_dec - timedelta(minutes=randint(90, 220))
        pid, age, sex = new_patient(age=age, sex=sex, kind="geri" if age >= 65 else "adult")
        eid = new_encounter_id("BOARD", i, arrive)
        add_enc(
            encounter_id=eid, patient_id=pid, age=age, sex=sex, source="er",
            arrival_ts=arrive, disposition_ts=None, encounter_type="inpatient",
            esi_or_priority=esi, chief_complaint_category=cc,
            required_level_of_care=loc, required_isolation=iso,
            required_equipment=eq, target_department=dept,
            admit_decision_ts=admit_dec, boarding_start_ts=board_start,
            current_status="waiting_for_bed",
        )
        boarders.append(eid)
    return boarders



def poisson_hour(lam):
    return int(rng.poisson(max(0.05, lam)))


def er_lambda(dt: datetime) -> float:
    hour = dt.hour
    wd = dt.weekday()
    if 0 <= hour < 6:
        base = 2.4
    elif 6 <= hour < 10:
        base = 4.6
    elif 10 <= hour < 16:
        base = 6.2
    elif 16 <= hour < 21:
        base = 7.4
    else:
        base = 4.8
    if wd >= 5:
        base *= 0.90
    if dt.date() == datetime(2026, 9, 1).date() and hour >= 16:
        base *= 1.85
    if dt.date() == datetime(2026, 9, 1).date() and 18 <= hour <= 22:
        base *= 1.15
    if dt.date() == datetime(2026, 9, 2).date() and hour < 7:
        base *= 1.35
    if dt.date() == datetime(2026, 9, 3).date() and hour < 7:
        base *= 1.25
    if dt.date() == datetime(2026, 9, 4).date() and hour < 7:
        base *= 1.15
    if dt.date() == datetime(2026, 9, 5).date() and hour < 7:
        base *= 1.20
    if dt.date() == datetime(2026, 9, 6).date() and hour < 7:
        base *= 1.15
    if dt.date() == datetime(2026, 9, 7).date() and hour < 7:
        base *= 1.18
    if dt.date() == datetime(2026, 9, 10).date() and hour < 7:
        base *= 1.16
    if dt.date() == datetime(2026, 9, 11).date() and hour < 7:
        base *= 1.20
    return base


def casualty_lambda(dt: datetime) -> float:
    hour = dt.hour
    wd = dt.weekday()
    if 0 <= hour < 7:
        base = 1.1
    elif 7 <= hour < 12:
        base = 3.2
    elif 12 <= hour < 18:
        base = 3.6
    elif 18 <= hour < 22:
        base = 2.8
    else:
        base = 1.4
    if wd >= 5:
        base *= 1.05
    if dt.date() == datetime(2026, 9, 1).date() and hour >= 16:
        base *= 1.10
    return base


def opd_day_volume(clinic: str, day: datetime) -> int:
    from util import weekday
    if not weekday(day):
        return 0
    slots = {"medicine": 85, "surgery": 45, "pediatrics": 50, "orthopedics": 40, "cardiology": 35}[clinic]
    if clinic == "medicine" and day.date() == datetime(2026, 9, 1).date():
        return 109
    noise = int(rng.integers(-6, 7))
    if day.weekday() == 0:
        noise += 6
    if day.weekday() == 4:
        noise -= 3
    return max(int(slots * 0.88), slots + noise)


def add_ambulatory():
    d = HISTORY_START
    while d < SNAPSHOT:
        n = poisson_hour(er_lambda(d) * 0.72)
        surge = d.date() == datetime(2026, 9, 1).date() and d.hour >= 16
        for j in range(n):
            minute = randint(0, 59)
            arrive = d.replace(minute=0, second=0, microsecond=0) + timedelta(minutes=minute)
            if arrive >= SNAPSHOT:
                continue
            kind = "geri" if rng.random() < 0.28 else ("peds" if rng.random() < 0.12 else "adult")
            age = sample_age(kind)
            pid, age, sex = new_patient(age=age, kind=kind)
            cc = complaint_for("Medicine", "ward", surge=surge)
            if surge:
                cc = choice(["resp_distress", "chest_pain", "abd_pain", "other", "trauma", "psych"],
                            [0.36, 0.32, 0.10, 0.12, 0.05, 0.05])
            esi = esi_for(cc, "ward")
            if surge:
                dtp = int(np.clip(rng.lognormal(3.6, 0.35), 18, 95))
            elif d.hour < 7:
                dtp = int(np.clip(rng.lognormal(3.2, 0.35), 12, 70))
            else:
                dtp = int(np.clip(rng.lognormal(2.7, 0.4), 5, 55))
            dtd = dtp + int(np.clip(rng.lognormal(4.6, 0.4), 40, 360))
            lwbs_p = 0.02
            if dtp > 40:
                lwbs_p = 0.07
            if surge and dtp > 35:
                lwbs_p = 0.11
            if rng.random() < lwbs_p:
                left = arrive + timedelta(minutes=int(np.clip(dtp * rng.uniform(0.6, 1.4), 20, 180)))
                if left > SNAPSHOT:
                    left = SNAPSHOT - timedelta(minutes=randint(1, 20))
                add_enc(
                    encounter_id=new_encounter_id("ED", arrive, j), patient_id=pid, age=age, sex=sex,
                    source="er", arrival_ts=arrive, disposition_ts=left, encounter_type="ed_visit",
                    esi_or_priority=esi, chief_complaint_category=cc, required_level_of_care="",
                    required_isolation="none", required_equipment="", target_department="Emergency",
                    current_status="left_without_being_seen",
                )
                continue
            dispo = arrive + timedelta(minutes=dtd)
            still_in = dispo > SNAPSHOT
            add_enc(
                encounter_id=new_encounter_id("ED", arrive, j), patient_id=pid, age=age, sex=sex,
                source="er", arrival_ts=arrive, disposition_ts=None if still_in else dispo,
                encounter_type="ed_visit", esi_or_priority=esi, chief_complaint_category=cc,
                required_level_of_care="", required_isolation="none", required_equipment="",
                target_department="Emergency",
                current_status="in_er_treatment" if still_in else "discharged",
            )
        nc = poisson_hour(casualty_lambda(d))
        for j in range(nc):
            minute = randint(0, 59)
            arrive = d.replace(minute=0, second=0, microsecond=0) + timedelta(minutes=minute)
            if arrive >= SNAPSHOT:
                continue
            kind = "adult" if rng.random() < 0.82 else ("peds" if rng.random() < 0.5 else "geri")
            age = sample_age(kind)
            pid, age, sex = new_patient(age=age, kind=kind)
            cc = choice(["trauma", "other", "abd_pain", "resp_distress"], [0.48, 0.28, 0.14, 0.10])
            esi = choice([3, 4, 5], [0.25, 0.50, 0.25])
            if 23 <= d.hour or d.hour < 7:
                dtp = int(np.clip(rng.normal(18, 5), 6, 40))
            else:
                dtp = int(np.clip(rng.normal(22, 8), 5, 55))
            dtd = dtp + int(np.clip(rng.normal(55, 18), 20, 140))
            dispo = arrive + timedelta(minutes=dtd)
            still_in = dispo > SNAPSHOT
            lwbs = rng.random() < 0.015
            if lwbs and not still_in:
                add_enc(
                    encounter_id=new_encounter_id("CAS", arrive, j), patient_id=pid, age=age, sex=sex,
                    source="casualty", arrival_ts=arrive, disposition_ts=arrive + timedelta(minutes=max(15, dtp)),
                    encounter_type="casualty_visit", esi_or_priority=esi, chief_complaint_category=cc,
                    required_level_of_care="", required_isolation="none", required_equipment="",
                    target_department="Emergency", current_status="left_without_being_seen",
                )
                continue
            add_enc(
                encounter_id=new_encounter_id("CAS", arrive, j), patient_id=pid, age=age, sex=sex,
                source="casualty", arrival_ts=arrive, disposition_ts=None if still_in else dispo,
                encounter_type="casualty_visit", esi_or_priority=esi, chief_complaint_category=cc,
                required_level_of_care="", required_isolation="none", required_equipment="",
                target_department="Emergency",
                current_status="in_casualty" if still_in else "discharged",
            )
        d += timedelta(hours=1)

    for j in range(8):
        arrive = SNAPSHOT - timedelta(minutes=randint(25, 280))
        kind = "geri" if rng.random() < 0.4 else "adult"
        age = sample_age(kind)
        pid, age, sex = new_patient(age=age, kind=kind)
        cc = choice(["resp_distress", "chest_pain", "abd_pain", "other", "psych", "trauma"],
                    [0.28, 0.24, 0.14, 0.16, 0.08, 0.10])
        esi = esi_for(cc, "ward")
        add_enc(
            encounter_id=new_encounter_id("EDNOW", j, arrive), patient_id=pid, age=age, sex=sex,
            source="er", arrival_ts=arrive, disposition_ts=None, encounter_type="ed_visit",
            esi_or_priority=esi, chief_complaint_category=cc, required_level_of_care="",
            required_isolation="none", required_equipment="", target_department="Emergency",
            current_status="in_er_treatment",
        )
    for j in range(3):
        arrive = SNAPSHOT - timedelta(minutes=randint(15, 90))
        age = sample_age("adult")
        pid, age, sex = new_patient(age=age, kind="adult")
        add_enc(
            encounter_id=new_encounter_id("CASNOW", j, arrive), patient_id=pid, age=age, sex=sex,
            source="casualty", arrival_ts=arrive, disposition_ts=None, encounter_type="casualty_visit",
            esi_or_priority=choice([4, 5], [0.6, 0.4]),
            chief_complaint_category=choice(["trauma", "other"], [0.6, 0.4]),
            required_level_of_care="", required_isolation="none", required_equipment="",
            target_department="Emergency", current_status="in_casualty",
        )

    clinics = [
        ("medicine", "Medicine"), ("surgery", "Surgery"), ("pediatrics", "Pediatrics"),
        ("orthopedics", "Orthopedics"), ("cardiology", "Cardiology"),
    ]
    day = HISTORY_START.date()
    end_day = SNAPSHOT.date()
    while day <= end_day:
        ddt = datetime(day.year, day.month, day.day, tzinfo=TZ)
        for clinic, dept in clinics:
            vol = opd_day_volume(clinic, ddt)
            if day == SNAPSHOT.date():
                vol = 0
            for j in range(vol):
                slot_min = int(np.clip(rng.normal(240, 140), 0, 510))
                arrive = datetime(day.year, day.month, day.day, 8, 0, tzinfo=TZ) + timedelta(minutes=slot_min)
                if arrive >= SNAPSHOT:
                    continue
                kind = "peds" if clinic == "pediatrics" else ("geri" if clinic == "cardiology" else "adult")
                age = sample_age(kind)
                if clinic != "pediatrics" and age < 18:
                    age = randint(18, 30)
                if clinic == "pediatrics" and age > 17:
                    age = randint(1, 16)
                pid, age, sex = new_patient(age=age, kind=kind)
                cc_map = {
                    "medicine": choice(["other", "chest_pain", "resp_distress", "abd_pain"], [0.55, 0.12, 0.15, 0.18]),
                    "surgery": choice(["other", "abd_pain", "trauma"], [0.55, 0.25, 0.20]),
                    "pediatrics": choice(["other", "resp_distress", "abd_pain"], [0.55, 0.30, 0.15]),
                    "orthopedics": choice(["trauma", "other"], [0.65, 0.35]),
                    "cardiology": choice(["chest_pain", "other"], [0.70, 0.30]),
                }
                dtp = int(np.clip(rng.normal(18 if clinic != "medicine" else 24, 8), 0, 75))
                if clinic == "medicine" and day == datetime(2026, 9, 1).date():
                    dtp = int(np.clip(rng.normal(38, 10), 10, 90))
                dtd = dtp + int(np.clip(rng.normal(28, 10), 10, 80))
                dispo = arrive + timedelta(minutes=dtd)
                add_enc(
                    encounter_id=new_encounter_id("OPD", clinic, arrive, j), patient_id=pid, age=age, sex=sex,
                    source="opd", arrival_ts=arrive, disposition_ts=dispo, encounter_type="opd_visit",
                    esi_or_priority="", chief_complaint_category=cc_map[clinic],
                    required_level_of_care="", required_isolation="none", required_equipment="",
                    target_department=dept, current_status="opd_complete",
                )
        day += timedelta(days=1)
