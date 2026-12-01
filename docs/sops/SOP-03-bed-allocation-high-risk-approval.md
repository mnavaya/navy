# SOP-03 Bed Allocation & High-Risk Approval

> **Status: DRAFT for organizational review — not approved for operational use.**
> SOP ID: MORUT-SOP-03 · Version 0.1 · Prepared 2026-11-04 · Owner: `[PLACEHOLDER: Director of Patient Flow / Bed Management]` · Approvers: `[PLACEHOLDER: CNO]`, `[PLACEHOLDER: CMO]` · Effective: `[PLACEHOLDER]`

## 1. Purpose
Define how bed-placement **suggestions** from the RGH allocation engine (`allocate_beds.py`) and the Ops Console **Ops & Beds** page are reviewed, approved, or overridden by authorized staff. The goal is that **every placement is decided by people** and that high-risk placements get documented approval.

## 2. Principles: what the system does and does not do
- The engine is **operational decision support**. It matches beds to operational attributes such as required level of care, isolation type, equipment, peds/adult, sex cohorting, home ward, and boarding time.
- **The system makes no clinical judgment.** It does not decide a patient's level of care, isolation need, acuity, diagnosis, or readiness for transfer or discharge. Those come from clinicians and enter the system as inputs. Expected-discharge figures are historical LOS benchmarks, "not a clinical readiness judgment" (`modules/README.md`).
- **High-risk proposals never auto-commit.** Approve/Override in the UI is **logged only** (`committed: False`) and does **not** update the bed board, `beds.csv`, or `allocations.csv`. Staff carry out the placement in the system of record (`[PLACEHOLDER: EHR ADT / bed board]`).
- Low-risk home-ward matches are written by the engine as `approved` by role `system` and reserved **pending a charge RN check**. Under this SOP, that status is a suggestion until the charge RN confirms.

## 3. Scope
Inpatient and observation bed placement for adult and pediatric units at RGH while the allocation engine/console is in use. Labor & delivery, OR/PACU, and behavioral health holds follow `[PLACEHOLDER: unit-specific procedures]`.

## 4. Roles

| Role | Responsibility | App permission |
|---|---|---|
| Ops manager / bed manager | Reviews proposals; **approves or overrides high-risk** proposals; documents reason | `beds.read`, `beds.allocate`, `beds.approve_high_risk` (`ops_manager` only) |
| Charge RN (receiving unit) | Confirms that the unit can safely accept (staffing, bed ready, equipment). Can veto. | Outside the app, or through the ops manager |
| Admitting / attending clinician | Owns the clinical inputs (level of care, isolation, equipment). Consulted on any level-of-care mismatch. | n/a (clinical) |
| Infection prevention | Consulted for isolation placement conflicts | n/a |
| Analyst | Read-only. **Never approves.** | `beds.read` |
| CFO / admin | No bed approval rights | — |

## 5. What counts as high-risk (as coded)
A proposal is flagged `risk_flag = high` (status `proposed`, reason `needs_approval_*`) when any of the following applies:

| Reason code | Trigger |
|---|---|
| `icu_or_hdu_level` | Required level of care is ICU or HDU |
| `critical_care_bed` | Proposed bed is an ICU/HDU bed |
| `isolation_required` | Encounter requires isolation |
| `isolation_bed` | Bed is on the Isolation ward or is negative-pressure capable |
| `peds` | Patient age < 18 |
| `level_mismatch` | One-level step-down or step-up overflow (step-down by more than one level is never proposed) |
| `overflow_off_service` | Bed is not on the patient's home ward |
| `no_matching_bed` (`alert_no_bed`) | No bed met the hard constraints, so escalate (§7) |

## 6. Procedure
1. **Inputs ready.** The clinical team records level of care, isolation, equipment, and target service in the system of record. The engine run or snapshot uses those inputs.
2. **Review the queue.** The ops manager opens **Ops & Beds** and reviews the high-risk proposals: score, constraints met, reason code.
3. **Verify with people.** For each high-risk proposal:
   - Confirm with the **receiving charge RN** that the bed is clean and ready, staffing is adequate, and equipment is present.
   - For `level_mismatch` or `critical_care_bed`, confirm with the **responsible clinician**.
   - For isolation reason codes, follow infection-prevention rules and consult IP if there is a conflict.
4. **Decide in the console.**
   - **Approve**: the suggestion is accepted. Add a note with who confirmed it (role, not patient details).
   - **Override**: the suggestion is not used. A note is **required by this SOP** (the app allows it to be blank), with a reason code such as `override_clinical_pref`, `unit_staffing`, `bed_not_ready`, or `ip_conflict`.
   - The decision is written to `ui/data/approvals_log.jsonl` and the hash-chained audit log (`beds.approved` / `beds.overridden`) with `committed: False`.
5. **Execute in the system of record.** Place, or cancel the reservation, in `[PLACEHOLDER: EHR ADT / bed board]`. The console does not do this.
6. **Low-risk suggestions.** The charge RN checks them before the transfer. If not accepted, release the reservation in the system of record and tell the ops manager.
7. **Notes must not contain PHI** beyond the encounter/allocation IDs already in the record. Never enter names or clinical narrative.

## 7. Escalation
| Situation | Escalate to | Time |
|---|---|---|
| `alert_no_bed`, or a patient boarding in ED longer than `[PLACEHOLDER: x h]` | House supervisor `[PLACEHOLDER: phone]` → capacity/surge plan | Immediately |
| Charge RN and ops manager disagree | House supervisor; then Administrator on call | `[PLACEHOLDER: 30 min]` |
| Clinical disagreement on level of care | Attending → Department chief / CMO on call | Per medical staff policy |
| Hospital occupancy at or above the surge threshold (Command Center) | Administrator on call; activate surge plan | `[PLACEHOLDER]` |

## 8. Records
- `allocations.csv` / `allocation_audit.json` (engine output with `audit_hash`)
- `ui/data/approvals_log.jsonl` and `ui/data/allocation_decisions.json`
- `modules/data/audit_log.jsonl` (`beds.*` events)
- Placement in the system of record
- Monthly report: share of high-risk proposals overridden, by reason code. Used to tune the engine, not to evaluate individual staff.

## 9. Review cycle
Every `[PLACEHOLDER: 6 months]` by Patient Flow, Nursing, and Medical Staff representatives. Also review after any safety event linked to placement, and before any change that would let the system commit placements automatically. That change would need governance approval and possibly a new regulatory assessment, e.g. ONC HTI-1 decision-support transparency, which `modules/README.md` lists as a horizon item.
