#!/usr/bin/env python3
from __future__ import annotations
import sys
from collections import Counter
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from config import OUT, SNAPSHOT, rng
from util import ts, write_csv, randint
from beds import build_beds
from encounters import (
    encounters, events, simulate_bed_history, add_boarders, add_ambulatory,
)
from wait_times import build_wait_times
from staffing import build_staffing
from medications import build_medications
from alloc_history import build_allocation_history


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    beds = build_beds()
    simulate_bed_history(beds)
    add_boarders()
    add_ambulatory()
    for b in beds:
        if not b["last_status_change_ts"]:
            b["last_status_change_ts"] = ts(SNAPSHOT - timedelta(hours=randint(1, 48)))
    wait_rows = build_wait_times()
    staff_rows = build_staffing()
    med_rows = build_medications()
    alloc_rows = build_allocation_history(beds)
    events.sort(key=lambda r: r["ts"])

    write_csv(OUT / "beds.csv", beds, [
        "bed_id", "ward_id", "ward_name", "department", "level_of_care",
        "isolation_capable", "equipment_flags", "sex_cohorting", "status",
        "last_status_change_ts",
    ])
    write_csv(OUT / "patients_encounters.csv", encounters, [
        "encounter_id", "patient_id", "age", "sex", "source", "arrival_ts",
        "disposition_ts", "encounter_type", "esi_or_priority",
        "chief_complaint_category", "required_level_of_care",
        "required_isolation", "required_equipment", "target_department",
        "admit_decision_ts", "boarding_start_ts", "current_status",
    ])
    write_csv(OUT / "bed_occupancy_events.csv", events, [
        "event_id", "ts", "bed_id", "encounter_id", "event_type", "actor_role",
    ])
    write_csv(OUT / "wait_times.csv", wait_rows, [
        "ts_hour", "area", "arrivals", "lwbs", "median_door_to_provider_min",
        "median_door_to_disposition_min", "patients_in_queue",
        "patients_boarding", "median_boarding_min",
    ])
    write_csv(OUT / "staffing.csv", staff_rows, [
        "shift_date", "shift", "unit", "budgeted_rn", "actual_rn",
        "budgeted_tech", "actual_tech", "census_at_shift_start",
        "hours_overtime", "sick_calls",
    ])
    write_csv(OUT / "medications.csv", med_rows, [
        "date", "ward_id", "antibiotic_dot", "high_alert_dispenses",
        "stockout_flags", "controlled_substance_variance_count",
    ])
    write_csv(OUT / "allocations.csv", alloc_rows, [
        "allocation_id", "ts", "encounter_id", "proposed_bed_id", "score",
        "constraints_met", "risk_flag", "status", "approved_by_role",
        "reason_code", "audit_hash",
    ])
    print("beds", len(beds), dict(Counter(b["status"] for b in beds)))
    print("encounters", len(encounters), dict(Counter(e["current_status"] for e in encounters)))
    print("events", len(events))
    print("wait_times", len(wait_rows))
    print("staffing", len(staff_rows))
    print("medications", len(med_rows))
    print("allocations_history", len(alloc_rows))
    print("waiting_for_bed", sum(1 for e in encounters if e["current_status"] == "waiting_for_bed"))
    print("unique_enc", len({e["encounter_id"] for e in encounters}), len(encounters))


if __name__ == "__main__":
    main()
