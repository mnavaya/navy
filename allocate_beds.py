#!/usr/bin/env python3
"""Bed allocation engine for Morut (synthetic ops data).

Hard constraints: isolation, level of care (step-down only with high risk),
required equipment, peds vs adult, blocked/cleaning beds ineligible.
Soft score: home-ward match, boarding hours, ESI 1-2, sex cohorting, avoid overflow.
High-risk (ICU, isolation, peds, overflow) never auto-commits.
Low-risk home-ward matches auto-reserve pending charge-RN glance.
"""
from __future__ import annotations

import csv
import hashlib
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Chicago")
SNAPSHOT = datetime(2026, 11, 7, 7, 0, 0, tzinfo=TZ)
ROOT = Path(__file__).resolve().parent
ISO_RANK = {"none": 0, "contact": 1, "droplet": 2, "airborne": 3, "negative_pressure": 4}
LOC_RANK = {"observation": 0, "ward": 1, "hdu": 2, "icu": 3}
HOME_WARDS = {
    "Critical Care": {"W-ICU", "W-HDU"},
    "Isolation": {"W-ISO"},
    "Emergency": {"W-OBS"},
    "Pediatrics": {"W-PED"},
    "Cardiology": {"W-CAR"},
    "Orthopedics": {"W-ORT"},
    "Surgery": {"W-SUR"},
    "Medicine": {"W-MSA", "W-MSB"},
}


def parse_ts(s):
    if not s:
        return None
    return datetime.fromisoformat(s)


def flags(s):
    return {x for x in (s or "").split(";") if x}


def read_csv(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fieldnames):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") if r.get(k, "") is not None else "" for k in fieldnames})


def hid(prefix, *parts):
    raw = "|".join(str(p) for p in parts)
    h = hashlib.sha256(f"alloc|{raw}".encode()).hexdigest()[:6].upper()
    return f"{prefix}-{h}"


def audit_hash(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()[:16]


def iso_covers(bed_iso, required):
    return ISO_RANK.get(bed_iso or "none", 0) >= ISO_RANK.get(required or "none", 0)


def loc_rank(x):
    return LOC_RANK.get((x or "ward").lower(), 1)


def hard_constraints(enc, bed):
    """Return (ok: bool, reasons: list[str], notes: list[str])."""
    reasons, notes = [], []
    if bed["status"] not in ("available",):
        reasons.append(f"bed_status={bed["status"]}")
    req_iso = enc.get("required_isolation") or "none"
    if not iso_covers(bed["isolation_capable"], req_iso):
        reasons.append("isolation_mismatch")
    req_eq = flags(enc.get("required_equipment"))
    have_eq = flags(bed.get("equipment_flags"))
    missing = req_eq - have_eq
    if missing:
        reasons.append("equipment_missing:" + ",".join(sorted(missing)))
    age = int(enc["age"])
    is_peds = age < 18
    bed_is_peds = bed["ward_id"] == "W-PED" or bed["department"] == "Pediatrics"
    if is_peds and not bed_is_peds:
        reasons.append("peds_requires_peds_ward")
    if (not is_peds) and bed_is_peds:
        reasons.append("adult_on_peds_ward")
    sex = enc.get("sex") or "U"
    cohort = bed.get("sex_cohorting") or "any"
    if cohort in ("male", "female"):
        need = "M" if cohort == "male" else "F"
        if sex != need:
            reasons.append("sex_cohort_mismatch")
    req_loc = (enc.get("required_level_of_care") or "ward").lower()
    bed_loc = (bed.get("level_of_care") or "ward").lower()
    step = loc_rank(bed_loc) - loc_rank(req_loc)
    if step < -1:
        # more than one level down is not allowed even as high-risk
        reasons.append("step_down_too_far")
    elif step < 0:
        notes.append("step_down")
    elif step > 0:
        notes.append("step_up_overflow")
    return (len(reasons) == 0, reasons, notes)


def is_home_ward(enc, bed):
    homes = HOME_WARDS.get(enc.get("target_department") or "", set())
    return bed["ward_id"] in homes


def high_risk(enc, bed, notes):
    if (enc.get("required_level_of_care") or "").lower() in ("icu", "hdu"):
        return True, "icu_or_hdu_level"
    if bed["level_of_care"] in ("icu", "hdu"):
        return True, "critical_care_bed"
    if (enc.get("required_isolation") or "none") != "none":
        return True, "isolation_required"
    if bed["ward_id"] == "W-ISO" or bed["isolation_capable"] == "negative_pressure":
        return True, "isolation_bed"
    if int(enc["age"]) < 18:
        return True, "peds"
    if "step_down" in notes or "step_up_overflow" in notes:
        return True, "level_mismatch"
    if not is_home_ward(enc, bed):
        return True, "overflow_off_service"
    return False, "home_ward_match"


def score_bed(enc, bed, notes, snapshot):
    score = 50.0
    if is_home_ward(enc, bed):
        score += 40
    elif bed["department"] == enc.get("target_department"):
        score += 15
    else:
        score -= 25
    bs = parse_ts(enc.get("boarding_start_ts"))
    if bs:
        hours = max(0.0, (snapshot - bs).total_seconds() / 3600.0)
        score += min(40.0, hours * 5.0)
    esi = str(enc.get("esi_or_priority") or "")
    if esi == "1":
        score += 25
    elif esi == "2":
        score += 15
    elif esi == "3":
        score += 5
    cohort = bed.get("sex_cohorting") or "any"
    if cohort != "any" and enc.get("sex") in ("M", "F"):
        score += 8
    req_loc = (enc.get("required_level_of_care") or "ward").lower()
    if (bed.get("level_of_care") or "ward").lower() == req_loc:
        score += 20
    if "step_down" in notes:
        score -= 15
    if "step_up_overflow" in notes:
        score -= 8
    # prefer not to consume isolation beds if not needed
    if (enc.get("required_isolation") or "none") == "none" and ISO_RANK.get(bed["isolation_capable"], 0) >= 2:
        score -= 12
    have_eq = flags(bed.get("equipment_flags"))
    req_eq = flags(enc.get("required_equipment"))
    if "telemetry" in have_eq and "telemetry" not in req_eq:
        score -= 18
    if "ventilator" in have_eq and "ventilator" not in req_eq:
        score -= 20
    return round(score, 1)


def patient_priority(enc, snapshot):
    esi = int(enc.get("esi_or_priority") or 5)
    bs = parse_ts(enc.get("boarding_start_ts")) or parse_ts(enc.get("admit_decision_ts")) or snapshot
    board_h = max(0.0, (snapshot - bs).total_seconds() / 3600.0)
    loc = loc_rank(enc.get("required_level_of_care") or "ward")
    return (esi, -loc, -board_h)


def allocate(beds, encounters, snapshot=SNAPSHOT):
    waiting = [e for e in encounters if e.get("current_status") == "waiting_for_bed"]
    waiting.sort(key=lambda e: patient_priority(e, snapshot))
    available = [b for b in beds if b["status"] == "available"]
    used_beds = set()
    used_enc = set()
    results = []
    audit = []
    for enc in waiting:
        eid = enc["encounter_id"]
        assert eid not in used_enc
        candidates = []
        rejected = []
        for bed in available:
            if bed["bed_id"] in used_beds:
                continue
            ok, reasons, notes = hard_constraints(enc, bed)
            if not ok:
                rejected.append({"bed_id": bed["bed_id"], "reasons": reasons})
                continue
            sc = score_bed(enc, bed, notes, snapshot)
            risk, risk_why = high_risk(enc, bed, notes)
            candidates.append((sc, bed, notes, risk, risk_why))
        candidates.sort(key=lambda x: -x[0])
        if not candidates:
            row = {
                "allocation_id": hid("ALC", "SNAP", eid),
                "ts": snapshot.isoformat(),
                "encounter_id": eid,
                "proposed_bed_id": "",
                "score": "",
                "constraints_met": "",
                "risk_flag": "high",
                "status": "alert_no_bed",
                "approved_by_role": "",
                "reason_code": "no_matching_bed",
            }
            row["audit_hash"] = audit_hash(row)
            results.append(row)
            used_enc.add(eid)
            audit.append({
                "encounter_id": eid, "decision": "alert_no_bed",
                "rejected_sample": rejected[:8], "n_rejected": len(rejected),
            })
            continue
        sc, bed, notes, risk, risk_why = candidates[0]
        used_beds.add(bed["bed_id"])
        used_enc.add(eid)
        met = ["isolation", "level_of_care", "equipment", "peds_adult", "bed_available"]
        if enc.get("sex") and bed.get("sex_cohorting") not in ("", "any"):
            met.append("sex_cohorting")
        if risk:
            status = "proposed"
            role = ""
            reason = "needs_approval_" + risk_why
        else:
            status = "approved"
            role = "system"
            reason = "auto_home_ward_match"
        # reserve immediately
        bed["status"] = "reserved"
        bed["last_status_change_ts"] = snapshot.isoformat()
        row = {
            "allocation_id": hid("ALC", "SNAP", eid, bed["bed_id"]),
            "ts": snapshot.isoformat(),
            "encounter_id": eid,
            "proposed_bed_id": bed["bed_id"],
            "score": sc,
            "constraints_met": ";".join(met),
            "risk_flag": "high" if risk else "low",
            "status": status,
            "approved_by_role": role,
            "reason_code": reason,
        }
        row["audit_hash"] = audit_hash(row)
        results.append(row)
        audit.append({
            "encounter_id": eid,
            "proposed_bed_id": bed["bed_id"],
            "score": sc,
            "risk": "high" if risk else "low",
            "risk_why": risk_why,
            "notes": notes,
            "status": status,
            "alternatives_top": [
                {"bed_id": c[1]["bed_id"], "score": c[0], "risk": c[3]} for c in candidates[1:4]
            ],
            "n_rejected": len(rejected),
        })
    assert len(used_enc) == len(waiting)
    assigned_beds = [r["proposed_bed_id"] for r in results if r["proposed_bed_id"]]
    assert len(assigned_beds) == len(set(assigned_beds))
    assigned_enc = [r["encounter_id"] for r in results]
    assert len(assigned_enc) == len(set(assigned_enc))
    return results, audit


def main():
    beds = read_csv(ROOT / "beds.csv")
    encs = read_csv(ROOT / "patients_encounters.csv")
    hist = read_csv(ROOT / "allocations.csv") if (ROOT / "allocations.csv").exists() else []
    events = read_csv(ROOT / "bed_occupancy_events.csv") if (ROOT / "bed_occupancy_events.csv").exists() else []

    results, audit = allocate(beds, encs, SNAPSHOT)

    # drop any prior snapshot-run rows (idempotent re-run)
    hist = [r for r in hist if r.get("ts") != SNAPSHOT.isoformat()]
    combined = hist + results
    write_csv(ROOT / "allocations.csv", combined, [
        "allocation_id", "ts", "encounter_id", "proposed_bed_id", "score",
        "constraints_met", "risk_flag", "status", "approved_by_role",
        "reason_code", "audit_hash",
    ])
    write_csv(ROOT / "beds.csv", beds, [
        "bed_id", "ward_id", "ward_name", "department", "level_of_care",
        "isolation_capable", "equipment_flags", "sex_cohorting", "status",
        "last_status_change_ts",
    ])

    ev_fields = ["event_id", "ts", "bed_id", "encounter_id", "event_type", "actor_role"]
    for r in results:
        if not r["proposed_bed_id"]:
            continue
        actor = "system" if r["status"] == "approved" else "bed_manager"
        events.append({
            "event_id": hid("EVT", "RSV", r["allocation_id"]),
            "ts": SNAPSHOT.isoformat(),
            "bed_id": r["proposed_bed_id"],
            "encounter_id": r["encounter_id"],
            "event_type": "reserve",
            "actor_role": actor,
        })
    write_csv(ROOT / "bed_occupancy_events.csv", events, ev_fields)

    log = {
        "hospital": "Morut",
        "synthetic": True,
        "snapshot_ts": SNAPSHOT.isoformat(),
        "engine": "allocate_beds.py",
        "n_waiting": sum(1 for e in encs if e.get("current_status") == "waiting_for_bed"),
        "n_results": len(results),
        "counts": {},
        "decisions": audit,
        "note": "SYNTHETIC data. Engine does not diagnose or replace clinical judgment. High-risk allocations require authorized staff approval.",
    }
    from collections import Counter
    log["counts"] = dict(Counter(r["status"] for r in results))
    log["risk_counts"] = dict(Counter(r["risk_flag"] for r in results))
    (ROOT / "allocation_audit.json").write_text(json.dumps(log, indent=2))

    print(f"=== Morut bed allocation @ {SNAPSHOT.strftime("%Y-%m-%d %H:%M")} America/Chicago ===")
    print(f"waiting_for_bed: {log["n_waiting"]}")
    print(f"results: {log["counts"]}")
    print(f"risk: {log["risk_counts"]}")
    for r in results:
        print(
            f"  {r["status"]:16} risk={r["risk_flag"]:4} score={str(r["score"]):6} "
            f"enc={r["encounter_id"]} bed={r["proposed_bed_id"] or "-"} {r["reason_code"]}"
        )
    print(f"wrote {ROOT / "allocations.csv"}")
    print(f"wrote {ROOT / "allocation_audit.json"}")


if __name__ == "__main__":
    main()
