# modules/ — Morut operational analytics API (synthetic, de-identified data)

Pure-Python (pandas / scikit-learn) functions that return **pandas DataFrames or dicts** for the ui/ worker.
All data is **synthetic and de-identified** (Morut is fictional). **No clinical predictions, no diagnosis** —
every output is operational (flow, capacity, revenue cycle, staffing, compliance).

Run: `python -m modules.cli <command> --role <admin|cfo|ops_manager|analyst>` · Tests: `python -m pytest -q modules/tests` (11 tests).
Data root defaults to the repo root; override with `MORUT_DATA_ROOT` (alias `RGH_DATA_ROOT`). Audit log path: `MORUT_AUDIT_LOG` (alias `RGH_AUDIT_LOG`) (default `modules/data/audit_log.jsonl`).

## Permissions & audit (wire this first)
`modules/permissions_ext.py` adds keys on top of `scripts/access_control.PERMISSIONS` (that file is not edited).
`permissions_ext.can(user, perm)` / `require(user, perm)` check base + extended keys. **UI pattern:**
```python
from modules import audit
audit.guarded(user, "capacity.read", "ui:capacity_tab")   # require() + logs success/denied to hash-chained log
data = capacity.snapshot()
```
| Key | admin | cfo | ops_manager | analyst |
|---|:-:|:-:|:-:|:-:|
| capacity.read | – | ✅ | ✅ | ✅ |
| capacity.simulate | – | – | ✅ | ✅ |
| discharge.read | – | – | ✅ | ✅ |
| denials.read | – | ✅ | – | ✅ |
| price_transparency.read | ✅ | ✅ | – | ✅ |
| workforce.read (unit ratios) | – | – | ✅ | ✅ |
| workforce.flags.read (staff-level fatigue flags) | – | – | ✅ | – |
| audit.write | ✅ | ✅ | ✅ | ✅ |
| audit.read / audit.verify | ✅ | – | – | – |
| interop.export | – | – | ✅ | ✅ |
| sustainability.read | ✅ | ✅ | ✅ | ✅ |
| quality.read | – | ✅ | ✅ | ✅ |

## Tab → API map
| Tab | Function | Returns |
|---|---|---|
| Command center | `capacity.snapshot()` | dict: `as_of`, `hospital_occupancy_pct`, `waiting_for_bed`, `by_ward` (DF: occupied/available/cleaning/reserved/blocked, occupancy_pct, pending_discharges_24h), `transfers_24h` (DF), `bottlenecks` (DF type/where/detail) |
| Surge what-if | `capacity.simulate_surge(er_arrival_pct=0, closed_wards=[], staffing_loss_pct=0, hours=72)` | dict: `timeline` DF (hour, ts, arrivals, admits, occupied, capacity, occupancy_pct, boarders), `peak_boarders`, `peak_occupancy_pct`, `params`, `assumptions` (list of str — show in UI) |
| Discharge | `discharge.expected_discharges()` | DF per current inpatient: encounter_id, ward_id, bed_id, los_so_far_h, median_h, p90_h, expected_discharge_ts/date, los_outlier, excess_days |
| | `discharge.discharge_before_noon(days=120)` | DF ward_id, discharges, dbn_rate (%; local time < 12:00), row `ALL` |
| | `discharge.avoidable_day_list()` | DF of inpatients beyond ward×level-of-care P90 LOS (barrier-review list) |
| | `discharge.los_benchmarks()` | DF ward × level of care: n, median_h, p90_h |
| Denials | `denials.train_and_backtest(train_frac=.7)` | dict: `backtest_auc`, `cutoff_date`, `threshold_denial_rate`, `coefficients` DF (feature, coef, odds_ratio), `model` |
| | `denials.risk_by("payer_class"\|"cost_center_id"\|"source")` | DF gross, denials, denial_rate_pct, mean_risk (0-100) |
| | `denials.score()` | DF of every finance batch with `risk_score` |
| | `denials.price_transparency_checklist(status=None)` | DF id, requirement, cfr, status (`unknown` default), source URL |
| Workforce | `workforce.ratios(last_days=14)` | DF unit×shift: patients_per_rn, acuity_adj_patients_per_rn, reference_ppr, shifts_below_reference, ot_hours, sick_calls |
| | `workforce.fatigue_flags()` | DF staff_id (de-identified, **synthetic roster**), shifts_14d, max_consecutive_days, double_shifts, ot_hours_14d, flag, reasons |
| Audit | `audit.log_event(user, action, resource, outcome="success", detail=None)`, `audit.verify()`, `audit.read_events(user=, action=)` | record dict / `{ok, records, first_bad_seq, error, head_hash}` / DF |
| Interop | `interop.export_bundle(status_filter=None, limit=None)`, `interop.validate_bundle(b)`, `interop.write_bundle(path, ...)` | FHIR R4 Bundle dict / `{ok, errors, error_count, resource_counts}` |
| Sustainability | `sustainability.metrics()` | dict: kwh_per_bed_day, waste_kg_per_patient_day, electricity_co2e_tonnes, co2e_kg_per_patient_day, `label`, `factor_source`, `daily` DF |
| ED flow / horizon | `quality.ed_throughput(days=7)`, `quality.regulatory_horizon()` | DF by area (LWBS rate, door-to-provider, boarding patient-hours) / DF item, relevance, source |

Timestamps in DataFrames are tz-aware UTC; convert to America/Chicago for display.

## Methods & assumptions
**Capacity snapshot** — bed status from `beds.csv`; pending discharges = current inpatients whose operational expected discharge is within 24h;
transfers = consecutive `occupy` events for one encounter in different wards within 24h; bottlenecks = ward ≥95% occupied, ≥3 beds cleaning, admitted patients waiting for a bed, queue >10.

**Surge simulator** (deterministic hourly flow model, not a forecast): baseline ER+casualty arrivals by hour-of-day (last 28 days of `wait_times.csv`) × historical ED→inpatient conversion;
discharges/h = census ÷ median inpatient LOS (Little's law); non-ED admissions are set so the baseline is in steady state; closed wards remove their beds;
staffing loss % cuts staffed beds and discharge throughput proportionally; no-bed admits board FIFO. See `capacity.ASSUMPTIONS`.

**Expected discharge** — operational benchmark only: admit time + historical median LOS for the same ward × required level of care (fallback ward, then hospital median; min n=10).
Outlier = LOS so far > P90. Not a clinical readiness judgment.

**Denial risk** — `finance/revenue_daily.csv` has no claim-level data, so the unit is a daily cost-center × payer × source batch. Label = batch denial rate in the top quartile of the
training window. L2 logistic regression on one-hot payer/source/cost center/day-of-week + log(encounters). Time-ordered backtest (first 70% of dates train, last 30% test).

**Price transparency** — checklist of the CMS Hospital Price Transparency requirements (45 CFR Part 180), source:
https://www.cms.gov/priorities/key-initiatives/hospital-price-transparency/hospitals . Status defaults to `unknown` (the project has no machine-readable file to audit).

**Workforce** — patients per RN = census_at_shift_start ÷ actual_rn; acuity adjustment multiplies by an illustrative weight per unit (ICU 2.5, HDU 1.67, Isolation 1.5, Tele/Peds/ED 1.25, else 1.0 — tune locally).
Reference ratios follow California Title 22 §70217 (ICU 1:2, step-down 1:3, telemetry/peds/ED 1:4, med-surg 1:5) as an illustrative benchmark only; Isolation and Observation references are local assumptions.
ER/Casualty have no census in `staffing.csv` so their ratios are blank. Staff-level flags use a **SYNTHETIC EXAMPLE roster** (unit-level counts in staffing.csv split into de-identified IDs);
flags: ≥5 consecutive days, >12 OT hours in 14 days, double shift. Workload signals for scheduling — not performance or health judgments.

**Audit (HIPAA-aligned)** — append-only JSONL; each record has `seq, ts (UTC), user, role, action, resource, outcome, detail, prev_hash, hash` where `hash = SHA-256(canonical JSON without hash)`.
`verify()` detects modification, deletion, reordering. Writes use an exclusive file lock and fsync; file mode 600. Aligns with HIPAA Security Rule audit controls (45 CFR 164.312(b),
https://www.hhs.gov/hipaa/for-professionals/security/index.html): record who accessed what, when, and whether it was allowed, including denials. Do not put PHI in `detail`.
Production should add: WORM/off-host replication, periodic anchoring of `head_hash`, retention policy (HIPAA documentation retention is 6 years, 45 CFR 164.316), and regular review.

**Interop (FHIR R4)** — Encounter (status, class via v3 ActCode IMP/EMER/AMB, subject, period, location), Location (wards `wa`, beds `bd` partOf ward, v2-0116 bed operational status),
Patient stub (id + gender only; no name/birthDate/address). All tagged `urn:rgh:synthetic|SYNTHETIC`. `validate()` checks R4 required elements (Encounter.status, Encounter.class), value sets,
period order, dangling references, and absence of identifying elements. Not a substitute for the official HL7 validator. Specs: https://hl7.org/fhir/R4/encounter.html, /location.html, /patient.html.

**Sustainability** — **no energy/waste data exists in this project**; `modules/data/sustainability_SYNTHETIC_EXAMPLE.csv` is generated (every row labelled
`SYNTHETIC EXAMPLE DATA`) scaled to real synthetic patient-days (night-shift census in staffing.csv). CO2e = electricity kWh × 0.34967 kg/kWh
(US EPA eGRID2023 U.S. average 770.884 lb CO2e/MWh, https://www.epa.gov/egrid/summary-data); use the local eGRID subregion rate for real reporting. Gas and waste CO2e not estimated.

## Modern / upcoming items included (`quality.regulatory_horizon()`)
CMS Interoperability & Prior Authorization Final Rule (CMS-0057-F) payer FHIR APIs; TEFCA; price transparency enforcement; HIPAA audit controls; ONC HTI-1 decision-support transparency
(relevant if predictive/ models are shown to staff). Also: ED LWBS/boarding metrics, staff-fatigue flags, scope-2 carbon metric, hash-chained audit.
