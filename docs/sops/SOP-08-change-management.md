# SOP-08 Change Management: Morut Ops Console & Supporting Infrastructure

> **Status: DRAFT for organizational review — not approved for operational use.**
> SOP ID: MORUT-SOP-08 · Version 0.1 · Prepared 2026-11-04 · Owner: `[PLACEHOLDER: Application Owner]` · Approvers: `[PLACEHOLDER: Change Advisory Board (CAB) chair]`, `[PLACEHOLDER: CISO]` · Effective: `[PLACEHOLDER]`

## 1. Purpose
Make sure changes to the Ops Console code, configuration, data pipelines, permissions, and the network and firewall rules protecting it are requested, assessed for risk (security, privacy, patient safety, finance controls), tested, approved, recorded, and reversible. Aligns with NIST SP 800-53 CM-3 (configuration change control) and CM-4 (impact analysis), and HIPAA evaluation (45 CFR 164.308(a)(8)) and risk management (164.308(a)(1)).

## 2. Scope
- Code in `ui/`, `modules/`, `scripts/`, `assistant/`, `predictive/`, `allocate_beds.py`, and the brief generators
- **Permissions and roles** (`scripts/access_control.py`, `modules/permissions_ext.py`, `docs/PERMISSIONS.md`)
- **Thresholds and business rules**: procurement `ADMIN_APPROVAL_THRESHOLD` (5000.0), `BUDGET_HARD_STOP`, `DEFAULT_BUDGETS`; security `ACK_ESCALATION_MINUTES` (3) and `CODE_TYPES`; the camera registry; bed allocation constraints, scoring, and high-risk rules
- Dependencies (`ui/requirements.txt`); runtime config (`HOST`, `PORT`, `MORUT_UI_SECRET` (alias `MORUT_UI_SECRET`), `MORUT_DATA_ROOT` (alias `MORUT_DATA_ROOT`), `MORUT_AUDIT_LOG` (alias `MORUT_AUDIT_LOG`))
- Firewall rules, WAF policy, TLS certificates, IdP/ZTNA groups
- Integrations (supplier EDI/punchout, VMS, paging, FHIR push): all **currently stubs**, and switching any of them on is a **major change**

## 3. Change classes
| Class | Examples | Approval |
|---|---|---|
| **Standard** (pre-approved) | TLS certificate renewal; patch-level dependency update with passing tests; adding a report to the library | Application owner; logged |
| **Normal – minor** | UI text/layout; new read-only chart; new analytics module behind an existing read permission | Application owner + peer reviewer |
| **Normal – major** | **Any permission/role change**; procurement thresholds or approval flow; security code types or escalation timer; bed allocation rules or anything affecting `beds.approve_high_risk`; audit-log format; enabling any integration stub; exposing a new port or firewall rule; connecting real or PHI data | **CAB**, including CISO and Privacy Officer. Also: CFO/Internal Audit for procurement changes; CNO/CMO for bed-allocation changes; Security Director for security-module changes; Clinical Engineering for Z2 network changes |
| **Emergency** | Fix for an active incident or critical vulnerability | Application owner + CISO (verbal OK); retrospective CAB within `[PLACEHOLDER: 2 business days]` |

## 4. Roles
Requester; Application owner; Peer reviewer (**not the author**); CAB; Implementer; Verifier (**not the implementer** for major changes).

## 5. Procedure
1. **Request:** ticket in `[PLACEHOLDER: change system]` with description, reason, class, affected files and permissions, risk assessment, test plan, rollback plan, and downtime need (SOP-07).
2. **Impact analysis (CM-4):**
   - Security and privacy: does it change who can see or do what? Does any new data field risk PHI (the audit `detail` field must never contain PHI)?
   - Patient safety: could it change bed proposals, alerting, or escalation timing?
   - Financial control: could it weaken segregation of duties or the budget hard stop?
   - Regulatory: e.g., ONC HTI-1 decision-support transparency if predictive outputs are shown to staff (horizon item in `modules/README.md`).
3. **Version control:** all code and config live in a git repository with protected main-branch merges. *No repository was found in the project directory on 2026-11-04 (app-security-controls G13). Set one up before go-live.* Secrets (`.secrets/`, `users.json`) are never committed; `.gitignore` already excludes them.
4. **Review:** peer code review. For permission changes, update `docs/PERMISSIONS.md` and `modules/README.md` in the **same** change, because the code comments say "Keep in sync with docs/PERMISSIONS.md".
5. **Test** in a non-production environment with synthetic data:
   - `python -m pytest -q modules/tests`, `python3 tests/test_users.py`, assistant tests, and the UI test suite (`ui/STATUS.md` reports the last results)
   - Role-matrix tests: each role is allowed or denied as expected for changed permissions
   - For procurement: self-approval blocked, over-budget blocked, the >$5k path requires admin
   - For beds: high-risk is never auto-committed
   - `audit.verify()` → `ok: true` after the test run
6. **Approve** per class (§3). Approvers must not be the author.
7. **Implement** in the approved window. Back up first (SOP-07 §5.1). Record the `head_hash` before and after.
8. **Verify** with the SOP-07 §5.4 checklist plus change-specific checks.
9. **Close:** link the commit hash, test evidence, approvals, and verification. Update the SOPs, architecture, and firewall docs if affected.
10. **Rollback** if verification fails or a defect affects safety, security, or financial controls: redeploy the previous version or commit, restore data if needed, and log a post-implementation review.

## 6. Separation of duties
For major changes, author, approver, and deployer are different people. Production admin access comes through PAM (architecture §5). Analysts and requesters never deploy.

## 7. Escalation
A change causing a patient-safety concern goes to the house supervisor, CNO, and an emergency rollback. A change causing a suspected security issue goes to SOP-05. An unauthorized change found in production goes to the CISO and is handled as a SEV-2 incident until explained.

## 8. Records
Change tickets, approvals, test evidence, commit hashes, deployment logs, before/after `head_hash`, firewall config diffs. Retain **6 years** (45 CFR 164.316(b)(2)) for changes affecting security controls.

## 9. Review cycle
Annually; CAB reviews change metrics (failed changes, emergency changes, unauthorized changes) every `[PLACEHOLDER: quarter]`.
