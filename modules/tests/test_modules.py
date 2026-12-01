import json, pytest, pandas as pd
from modules import capacity, discharge, denials, workforce, audit, interop, sustainability, quality, permissions_ext as pe

def test_permissions():
    assert pe.can({"role": "cfo"}, "denials.read") and not pe.can({"role": "ops_manager"}, "denials.read")
    assert pe.can({"role": "ops_manager"}, "beds.allocate")  # base perms preserved
    assert not pe.can({"role": "analyst"}, "workforce.flags.read")
    with pytest.raises(PermissionError): pe.require({"username": "a", "role": "admin"}, "capacity.read")

def test_snapshot():
    s = capacity.snapshot(); bw = s["by_ward"]
    assert bw.total.sum() == 350 and bw.occupancy_pct.between(0, 100).all() and {"type", "where"} <= set(s["bottlenecks"].columns)

def test_surge_monotonic():
    base = capacity.simulate_surge(); surge = capacity.simulate_surge(30, ["W-ORT"], 10)
    assert len(base["timeline"]) == 72 and surge["peak_boarders"] >= base["peak_boarders"] and base["assumptions"]

def test_discharge():
    d = discharge.expected_discharges(); assert len(d) > 0 and d.expected_discharge_ts.notna().all()
    dbn = discharge.discharge_before_noon(); assert dbn.dbn_rate.between(0, 100).all()
    assert discharge.avoidable_day_list().los_outlier.all()

def test_denials():
    f = denials.train_and_backtest(); assert 0.5 <= f["backtest_auc"] <= 1 and len(f["coefficients"])
    assert set(denials.risk_by("payer_class", f).payer_class) >= {"medicare", "medicaid"}
    c = denials.price_transparency_checklist(); assert c.source.str.startswith("https://www.cms.gov").all() and len(c) >= 7

def test_workforce():
    r = workforce.ratios().dropna(subset=["patients_per_rn"]); assert len(r) and (r.acuity_adj_patients_per_rn >= r.patients_per_rn - 1e-9).all()
    ro = workforce.synthetic_roster(); f = workforce.fatigue_flags(roster=ro)
    assert ro.synthetic.all() and f.staff_id.str.startswith("RN-").all() and "flag" in f

def test_audit_chain(tmp_path):
    p = tmp_path / "a.jsonl"
    for i in range(5): audit.log_event({"username": "u", "role": "analyst"}, "read", f"r{i}", path=p)
    assert audit.verify(p)["ok"] and audit.verify(p)["records"] == 5
    lines = p.read_text().splitlines(); r = json.loads(lines[2]); r["resource"] = "tampered"; lines[2] = json.dumps(r)
    p.write_text("\n".join(lines) + "\n"); v = audit.verify(p); assert not v["ok"] and v["first_bad_seq"] == 3
    p.write_text("\n".join(lines[:1] + lines[2:]) + "\n"); assert not audit.verify(p)["ok"]  # deletion

def test_guarded_denied_is_logged(tmp_path):
    p = tmp_path / "g.jsonl"
    with pytest.raises(PermissionError): audit.guarded({"username": "x", "role": "admin"}, "denials.read", "t", path=p)
    assert json.loads(p.read_text())["outcome"] == "denied"

def test_fhir():
    b = interop.export_bundle(status_filter=["admitted_in_bed", "waiting_for_bed"]); v = interop.validate_bundle(b)
    assert v["ok"], v["errors"][:5]
    assert v["resource_counts"]["Location"] == 360 and v["resource_counts"]["Encounter"] > 0
    assert interop.validate({"resourceType": "Patient", "id": "p", "name": [{}]})
    assert interop.validate({"resourceType": "Encounter", "id": "e", "status": "bogus", "class": {"code": "IMP"}})

def test_sustainability():
    m = sustainability.metrics(); assert "SYNTHETIC" in m["label"] and m["kwh_per_bed_day"] > 0 and "epa.gov" in m["factor_source"]

def test_quality():
    assert len(quality.ed_throughput()) and quality.regulatory_horizon().source.str.startswith("https://").all()
