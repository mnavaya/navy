# SOP-02 Procurement Requisition & Approval

> **Status: DRAFT for organizational review — not approved for operational use.**
> SOP ID: MORUT-SOP-02 · Version 0.1 · Prepared 2026-11-04 · Owner: `[PLACEHOLDER: Director of Supply Chain]` · Approvers: `[PLACEHOLDER: CFO]`, `[PLACEHOLDER: Internal Audit]` · Effective: `[PLACEHOLDER]`

## 1. Purpose
Make sure every purchase request goes through documented approvals with **segregation of duties**, budget control, and a full audit trail before a purchase order (PO) is issued.

## 2. Scope
Requisitions created in the Ops Console **Procurement** module (`modules/procurement.py`) for: Kitchen/Food Services, Pharmacy, ER, ICU, MedSurg, Facilities, Laboratory.
**Important limits of the current system:**
- The supplier catalog and prices are **EXAMPLE data** (e.g., "Sysco (EXAMPLE)") and are not real quotes.
- POs are **printable/export only**. **No order is sent to any supplier.** The supplier interface (`transmit_po_to_supplier`) is a stub that raises an error.
- The ledger is synthetic and is **not posted** to AP or the GL.
- Controlled substances, capital equipment, contracts, and emergency purchases follow `[PLACEHOLDER: separate policies]` and are out of scope.

## 3. Roles and permissions

| Role | Can do | Cannot do |
|---|---|---|
| Requester (`requester`) | Create/edit draft requisitions for **own department only**; submit; receive goods | Approve anything |
| Department head (`dept_head`) | Approve or reject submitted requisitions for **own department**; may also request | Approve own requisitions; approve other departments |
| Finance approver (`finance_approver`, also `cfo`) | Finance approval/rejection; budget check | Approve own requisitions; approve if over budget (hard stop) |
| Administrator (`admin`) | **Final approval for totals > $5,000**; catalog management | Approve own requisitions. **By policy (see §4.6), must not act at more than one approval level on the same requisition.** |
| Receiver (`requester`, `dept_head`, `ops_manager`, `admin`) | Record receipt against a PO | — |
| Viewers (`analyst`, `ops_manager`, `cfo`) | Dashboards / reads | Approve (analyst never approves) |

## 4. Procedure

### 4.1 Create (requester)
1. **Procurement → New requisition.** The department defaults to your own; requesters cannot create for another department.
2. Add catalog lines. Only categories allowed for your department can be added, and quantity must be > 0.
3. **One supplier per requisition (v1 rule).** Split mixed-supplier needs into separate requisitions.
4. Add a business justification in notes. **No patient identifiers.**
5. **Submit.** Status goes `draft → submitted`.

### 4.2 Department approval
1. The dept head opens the **Approval queue**. Only own-department requisitions not raised by them appear.
2. Check need, quantity, and alternatives. **Approve** (`→ dept_approved`) or **Reject** with a written reason (`→ rejected`; the requester can edit and resubmit).

### 4.3 Finance approval
1. The finance approver reviews `dept_approved` items against the department's monthly budget, which the dashboard shows as budget, spent, and remaining.
2. **Budget hard stop:** if the total exceeds the remaining budget, the system blocks approval and logs a denied event. Options: reject, ask the requester to reduce, or request a budget transfer under `[PLACEHOLDER: budget policy]`.
3. On approval (`→ finance_approved`):
   - **Total ≤ $5,000:** the PO is generated automatically (`→ po_issued`).
   - **Total > $5,000:** the requisition goes to the admin queue.

### 4.4 Admin approval (> $5,000 only)
1. Admin reviews and approves (`→ admin_approved`, then a PO is generated automatically) or rejects.
2. The system refuses admin approval when it isn't required (total ≤ $5,000).

### 4.5 PO and ordering
1. The PO number has the form `PO-YYYYMM-XXXXXX`. The PO is printable and flagged "SYNTHETIC PO — supplier integration NOT WIRED".
2. **Placing the real order** with a supplier is a manual step through `[PLACEHOLDER: purchasing desk / ERP]` that happens outside this system. Attach the PO number to that order.
3. **Receiving:** record quantities received against PO lines. The PO moves to partially_received or received, then closed.

### 4.6 Segregation-of-duties rules (enforced + policy)
| Rule | Enforced by system? |
|---|---|
| No one approves or rejects their own requisition | **Yes** (`_deny_self_approve`) |
| Dept head approves only own department | **Yes** |
| Finance cannot approve over budget | **Yes** (hard stop) |
| > $5,000 needs admin after finance | **Yes** |
| One person must not approve at two levels (dept + finance + admin) of the same requisition | **No, policy only.** Monthly control check in §6. Code change recommended (app-security-controls G8). |
| Requester should not receive goods for their own requisition above `[PLACEHOLDER: $ amount]` | **No, policy only** |
| Admin should not create requisitions except for IT/admin needs, and then needs dept + finance approval by others | **No, policy only** |

## 5. Escalation
- Requisitions pending more than `[PLACEHOLDER: 2 business days]` at any level go to the next-level approver's manager.
- Urgent patient-care supply needs: use `[PLACEHOLDER: emergency/stat purchasing procedure]` and record the requisition afterwards within `[PLACEHOLDER: 1 business day]`.
- Suspected fraud or bypass: contact Compliance `[PLACEHOLDER: hotline]` and Internal Audit.

## 6. Records and controls
- `modules/data/procurement.sqlite`: requisitions (with `dept_approved_by/at`, `finance_approved_by/at`, `admin_approved_by/at`, rejection reasons), lines, POs, receipts.
- `modules/data/audit_log.jsonl`: `procurement.*` events, including denied over-budget attempts.
- **Monthly control check (Internal Audit / Finance):** list requisitions where the same username appears in two or more approval fields. Also check POs issued without the required approvals, and approvals that were denied for budget. Sign the report and keep it.
- Retention: `[PLACEHOLDER: per finance records schedule]`.

## 7. Review cycle
Annually; whenever thresholds change (`ADMIN_APPROVAL_THRESHOLD` = 5000.0 in code); and before any real supplier integration is enabled (SOP-08).
