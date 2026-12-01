"""FHIR R4 mapping (Encounter, Location, Patient stub) for SYNTHETIC de-identified data + required-field validation.
Spec: https://hl7.org/fhir/R4/encounter.html , https://hl7.org/fhir/R4/location.html , https://hl7.org/fhir/R4/patient.html
"""
from __future__ import annotations
import json
from pathlib import Path
import pandas as pd
from ._data import load, ts

SYS = "urn:rgh:synthetic"
ACT = "http://terminology.hl7.org/CodeSystem/v3-ActCode"
CLASS = {"inpatient": ("IMP", "inpatient encounter"), "ed_visit": ("EMER", "emergency"), "casualty_visit": ("EMER", "emergency"), "opd_visit": ("AMB", "ambulatory")}
STATUS = {"discharged": "finished", "opd_complete": "finished", "left_without_being_seen": "cancelled", "admitted_in_bed": "in-progress",
          "waiting_for_bed": "in-progress", "in_er_treatment": "in-progress", "in_casualty": "in-progress"}
BED_OP = {"occupied": "O", "available": "U", "cleaning": "H", "reserved": "K", "blocked_maintenance": "C"}  # v2-0116
SEX = {"M": "male", "F": "female"}
SYNTH_TAG = {"system": SYS, "code": "SYNTHETIC", "display": "Synthetic de-identified example data"}

def _iso(x):
    t = ts(pd.Series([x])).iloc[0]; return None if pd.isna(t) else t.isoformat()

def patient(pid: str, sex: str | None = None) -> dict:
    r = {"resourceType": "Patient", "id": pid, "meta": {"tag": [SYNTH_TAG]}, "identifier": [{"system": f"{SYS}/patient", "value": pid}]}
    if sex in SEX: r["gender"] = SEX[sex]
    return r  # no name/birthDate/address: de-identified stub

def location_ward(ward_id, ward_name):
    return {"resourceType": "Location", "id": ward_id, "meta": {"tag": [SYNTH_TAG]}, "status": "active", "name": ward_name, "mode": "instance",
            "physicalType": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/location-physical-type", "code": "wa", "display": "Ward"}]}}

def location_bed(b: dict) -> dict:
    return {"resourceType": "Location", "id": b["bed_id"], "meta": {"tag": [SYNTH_TAG]}, "status": "inactive" if b["status"] == "blocked_maintenance" else "active",
            "operationalStatus": {"system": "http://terminology.hl7.org/CodeSystem/v2-0116", "code": BED_OP.get(b["status"], "U")},
            "name": b["bed_id"], "mode": "instance", "partOf": {"reference": f"Location/{b['ward_id']}"},
            "physicalType": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/location-physical-type", "code": "bd", "display": "Bed"}]}}

def encounter(e: dict, bed_id: str | None = None) -> dict:
    code, disp = CLASS.get(e["encounter_type"], ("AMB", "ambulatory")); st = STATUS.get(e["current_status"], "unknown")
    period = {"start": _iso(e["arrival_ts"])}
    if st in ("finished", "cancelled") and isinstance(e.get("disposition_ts"), str): period["end"] = _iso(e["disposition_ts"])
    r = {"resourceType": "Encounter", "id": e["encounter_id"], "meta": {"tag": [SYNTH_TAG]}, "status": st,
         "class": {"system": ACT, "code": code, "display": disp}, "subject": {"reference": f"Patient/{e['patient_id']}"}, "period": period,
         "serviceType": {"text": e.get("target_department")}}
    if bed_id: r["location"] = [{"location": {"reference": f"Location/{bed_id}"}, "status": "active" if st == "in-progress" else "completed"}]
    return r

REQUIRED = {"Encounter": ["resourceType", "id", "status", "class"], "Location": ["resourceType", "id"], "Patient": ["resourceType", "id"]}
ENC_STATUS = {"planned", "arrived", "triaged", "in-progress", "onleave", "finished", "cancelled", "entered-in-error", "unknown"}

def validate(res: dict) -> list[str]:
    """Checks R4 required (1..1) elements + value sets we emit + de-identification. Not a full FHIR validator."""
    errs = [f"{res.get('resourceType')}/{res.get('id')}: missing {k}" for k in REQUIRED.get(res.get("resourceType"), ["resourceType"]) if not res.get(k)]
    if res.get("resourceType") == "Encounter":
        if res.get("status") not in ENC_STATUS: errs.append(f"Encounter/{res.get('id')}: invalid status")
        if not res.get("class", {}).get("code"): errs.append(f"Encounter/{res.get('id')}: class.code missing")
        p = res.get("period", {})
        if p.get("end") and p.get("start") and p["end"] < p["start"]: errs.append(f"Encounter/{res.get('id')}: period.end < start")
    if res.get("resourceType") == "Patient":
        for k in ("name", "birthDate", "address", "telecom"):
            if k in res: errs.append(f"Patient/{res.get('id')}: contains identifying element {k}")
    return errs

def export_bundle(status_filter: list[str] | None = None, limit: int | None = None) -> dict:
    e = load("patients_encounters.csv"); beds = load("beds.csv")
    if status_filter: e = e[e.current_status.isin(status_filter)]
    if limit: e = e.tail(limit)
    ev = load("bed_occupancy_events.csv"); occ = ev[ev.event_type == "occupy"].drop_duplicates("encounter_id", keep="last").set_index("encounter_id").bed_id
    res = [location_ward(w, n) for w, n in beds[["ward_id", "ward_name"]].drop_duplicates().itertuples(index=False)]
    res += [location_bed(b) for b in beds.to_dict("records")]
    res += [patient(p, s) for p, s in e[["patient_id", "sex"]].drop_duplicates("patient_id").itertuples(index=False)]
    res += [encounter(r, occ.get(r["encounter_id"])) for r in e.to_dict("records")]
    return {"resourceType": "Bundle", "type": "collection", "meta": {"tag": [SYNTH_TAG]},
            "entry": [{"fullUrl": f"urn:uuid:{r['resourceType']}-{r['id']}", "resource": r} for r in res]}

def validate_bundle(b: dict) -> dict:
    errs = [x for en in b["entry"] for x in validate(en["resource"])]
    ids = {f"{en['resource']['resourceType']}/{en['resource']['id']}" for en in b["entry"]}
    for en in b["entry"]:
        r = en["resource"]; refs = [r.get("subject", {}).get("reference")] + [l["location"]["reference"] for l in r.get("location", [])] + [r.get("partOf", {}).get("reference")]
        errs += [f"{r['resourceType']}/{r['id']}: dangling reference {x}" for x in refs if x and x not in ids]
    counts = pd.Series([en["resource"]["resourceType"] for en in b["entry"]]).value_counts().to_dict()
    return {"ok": not errs, "errors": errs[:100], "error_count": len(errs), "resource_counts": counts}

def write_bundle(path: str | Path, **kw) -> dict:
    b = export_bundle(**kw); Path(path).write_text(json.dumps(b, indent=1)); return validate_bundle(b)
