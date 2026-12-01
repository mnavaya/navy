from __future__ import annotations
from datetime import datetime, timedelta
from config import rng, TZ
from util import ts, choice, randint, hid, audit_hash
from encounters import encounters, add_event

def build_allocation_history(beds):
    rows = []
    enc_ids = [e["encounter_id"] for e in encounters if e["encounter_type"] == "inpatient"]
    bed_ids = [b["bed_id"] for b in beds]
    t = datetime(2026, 8, 31, 7, 0, tzinfo=TZ)
    end = datetime(2026, 9, 11, 3, 0, tzinfo=TZ)
    n = 0
    reason_map = {
        "approved": ["home_ward_match", "capacity_balance", "esi_priority", "auto_home_ward_match"],
        "overridden": ["override_clinical_pref"],
        "rejected": ["rejected_wrong_cohort", "rejected_isolation_mismatch"],
        "expired": ["expired_unacked"],
        "proposed": ["needs_approval"],
        "alert_no_bed": ["no_matching_bed"],
    }
    while t <= end:
        n_this = randint(8, 14) if (t.date() == datetime(2026, 9, 1).date() and t.hour >= 19) else randint(4, 9)
        used_e, used_b = set(), set()
        for i in range(n_this):
            n += 1
            eid = enc_ids[(n * 17 + i * 3) % len(enc_ids)]
            if eid in used_e:
                eid = enc_ids[(n * 29 + i * 7) % len(enc_ids)]
            used_e.add(eid)
            status = choice(
                ["approved", "approved", "approved", "overridden", "rejected", "expired", "proposed", "alert_no_bed"],
                [0.42, 0.18, 0.10, 0.08, 0.06, 0.05, 0.06, 0.05],
            )
            bid = ""
            if status != "alert_no_bed":
                bid = bed_ids[(n * 13 + i * 5) % len(bed_ids)]
                if bid in used_b:
                    bid = bed_ids[(n * 11 + i * 9) % len(bed_ids)]
                used_b.add(bid)
            score = "" if status == "alert_no_bed" else round(float(rng.uniform(35, 92)), 1)
            risk = "high" if status == "alert_no_bed" else choice(["low", "low", "low", "high"], [0.4, 0.3, 0.15, 0.15])
            role = ""
            if status == "approved":
                role = choice(["system", "bed_manager", "charge_rn"], [0.45, 0.35, 0.20])
            elif status == "overridden":
                role = choice(["house_supervisor", "bed_manager"], [0.5, 0.5])
            elif status == "rejected":
                role = "charge_rn"
            payload = {
                "allocation_id": hid("ALC", n, t, eid),
                "ts": ts(t),
                "encounter_id": eid,
                "proposed_bed_id": bid,
                "score": score,
                "constraints_met": "" if status == "alert_no_bed" else "isolation;level_of_care;equipment;peds_adult;bed_available",
                "risk_flag": risk,
                "status": status,
                "approved_by_role": role,
                "reason_code": choice(reason_map[status]),
            }
            payload["audit_hash"] = audit_hash(payload)
            rows.append(payload)
            if bid and status in ("approved", "overridden"):
                add_event(t + timedelta(minutes=randint(1, 12)), bid, eid, "allocate", role or "bed_manager")
            if bid and status == "rejected":
                add_event(t + timedelta(minutes=randint(1, 8)), bid, eid, "reject", role or "charge_rn")
            if bid and status == "overridden":
                add_event(t + timedelta(minutes=randint(1, 8)), bid, eid, "override", role or "house_supervisor")
        t += timedelta(hours=4)
    return rows
