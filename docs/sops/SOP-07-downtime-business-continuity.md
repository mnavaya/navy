# SOP-07 Downtime & Business Continuity (Morut Ops Console)

> **Status: DRAFT for organizational review — not approved for operational use.**
> SOP ID: MORUT-SOP-07 · Version 0.1 · Prepared 2026-11-04 · Owner: `[PLACEHOLDER: Application Owner]` · Approvers: `[PLACEHOLDER: CIO]`, `[PLACEHOLDER: Emergency Management]`, `[PLACEHOLDER: CNO]` · Effective: `[PLACEHOLDER]`

## 1. Purpose
Keep hospital operations safe when the Morut Ops Console, or systems it depends on, are unavailable (planned or unplanned), and restore it in a controlled way. Supports the HIPAA contingency plan standard (45 CFR 164.308(a)(7): data backup, disaster recovery, and emergency-mode operation plans), CMS emergency preparedness (42 CFR 482.15), and NIST SP 800-34.

## 2. Scope
All console functions: overview, Ops & Beds, Command Center/surge, Discharge, Staffing/Workforce, Finance/Denials, Market Intel, Forecasts, Assistant, Briefs/Reports, Procurement, Security & Safety, Audit, Interop, Sustainability, Admin.

## 3. Criticality and downtime workaround

| Function | Criticality (DRAFT) | Downtime workaround |
|---|---|---|
| **Security & Safety (panic alerts / board)** | **High**, but not life-critical, because the primary channels are phone, overhead, and hardware panic | Primary channels **only** (SOP-01). Security desk keeps a paper alert log `[PLACEHOLDER: form]`. |
| Ops & Beds / Command Center | High | Bed board in the system of record `[PLACEHOLDER]`. Paper or whiteboard bed tracking. Bed huddles every `[PLACEHOLDER: 2 h]`. High-risk approvals recorded on the downtime approval form. |
| Procurement | Medium | Paper requisition with the **same approval chain and $5,000 threshold**. Enter it in the system within `[PLACEHOLDER: 2 business days]` after recovery, with a note "downtime entry". |
| Discharge / Workforce / Staffing | Medium | Unit census sheets; staffing office spreadsheet |
| Finance, Denials, Market Intel, Forecasts, Reports, Briefs, Assistant, Sustainability, Interop | Low | Defer; use the last delivered brief or report |
| Audit / Admin | Low for operations, **high for security** | No account changes during downtime except emergency deprovisioning (SOP-04 / IdP) |

RTO/RPO (DRAFT): Security module `[PLACEHOLDER: RTO 4 h / RPO 1 h]`; Beds `[PLACEHOLDER: RTO 8 h / RPO 24 h]`; others `[PLACEHOLDER: RTO 72 h / RPO 24 h]`.

## 4. Roles
| Role | Responsibility |
|---|---|
| Service desk | Receives reports; posts the downtime notice; opens the incident |
| Application owner | Diagnoses; decides on failover or restore; declares up/down |
| House supervisor / Ops manager | Activates unit downtime procedures; runs bed huddles |
| Security desk | Switches to paper logging for alerts |
| Supply Chain | Paper requisitions |
| Emergency Management / Incident Commander | Activates HICS when downtime lasts longer than `[PLACEHOLDER: 4 h]` or is caused by a cyber incident (SOP-05) |

## 5. Procedure

### 5.1 Planned downtime
1. Change approved under SOP-08 with a downtime window outside peak flow (`[PLACEHOLDER: e.g. 02:00–04:00 CT]`).
2. Notify users `[PLACEHOLDER: 48 h]` ahead, with a reminder 1 hour before.
3. Before starting: back up `users.json`, `modules/data/*.sqlite`, `modules/data/audit_log.jsonl`, and `ui/data/*`. Record `audit.verify()` → `head_hash`.
4. After the change: run the verification checklist (§5.4).

### 5.2 Unplanned downtime
1. **Detect:** monitoring fails `/healthz`, or users report it. The service desk confirms and opens an incident.
2. **Announce:** "Morut Ops Console unavailable — use downtime procedures" via `[PLACEHOLDER: overhead/email/Teams/text]` within `[PLACEHOLDER: 15 min]`.
3. **Activate workarounds** (§3). Download the latest printed briefs, which are generated daily (`morning-brief-YYYY-MM-DD.md` and CFO briefs), and keep them in the downtime binder.
4. **If cyber-related:** go to SOP-05 at once. **Do not restore** until the IR Lead clears it.
5. **Escalate:** past `[PLACEHOLDER: 1 h]` to the CIO; past `[PLACEHOLDER: 4 h]` to Emergency Management/HICS.

### 5.3 Restore
1. Find the cause. If data is corrupted or compromised, restore from the latest clean backup (architecture §8; offline/immutable copy if ransomware).
2. Start with `cd ui && ./run.sh`, with `MORUT_UI_SECRET` (alias `MORUT_UI_SECRET`) from the secret manager and `HOST` bound behind the proxy.
3. Run `audit.verify()` on the restored log. If `ok: false`, **stop** and escalate to SOP-05.

### 5.4 Verification checklist (before declaring "up")
- [ ] `/healthz` returns `ok: true`
- [ ] Test logins per role (one account each for ops_manager, security, and finance_approver) succeed; a disabled test account fails
- [ ] Security board loads and a test alert can be raised, acknowledged, and resolved (marked TEST)
- [ ] Ops & Beds shows current proposals; approvals log is writable
- [ ] Procurement queue loads
- [ ] `audit.verify()` → `ok: true`; new `head_hash` recorded
- [ ] Module tests pass (`python -m pytest -q modules/tests`), if run in the environment

### 5.5 Back-entry and reconciliation
Paper alerts, bed approvals, and requisitions are entered in the system within the agreed window, each marked "downtime entry" with the original paper time. Paper originals are kept per §7.

## 6. Testing
Restore test `[PLACEHOLDER: quarterly]`. Full downtime drill (including paper workflows) `[PLACEHOLDER: annually]`, combined with the emergency preparedness testing program. Record the results.

## 7. Records
Downtime incident record and timeline; paper forms; back-entry reconciliation; verification checklist; restore test results. Retain per `[PLACEHOLDER]` (≥ 6 years recommended for HIPAA-related documentation).

## 8. Review cycle
Annually; after any unplanned downtime longer than `[PLACEHOLDER: 4 h]`; after major changes (SOP-08).
