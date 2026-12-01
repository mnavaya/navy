# SOP-06 CCTV Access & Privacy

> **Status: DRAFT for organizational review — not approved for operational use. Legal counsel must confirm state recording and privacy laws.**
> SOP ID: MORUT-SOP-06 · Version 0.1 · Prepared 2026-11-04 · Owner: `[PLACEHOLDER: Director of Security]` · Approvers: `[PLACEHOLDER: Privacy Officer]`, `[PLACEHOLDER: General Counsel]` · Effective: `[PLACEHOLDER]`

## 1. Purpose
Make sure video surveillance at RGH is used only for safety and security, is viewed only by authorized people, respects patient and staff privacy, and leaves an auditable record of who viewed or exported footage.

## 2. Scope
All RGH cameras, video management systems (VMS), and the Ops Console **CCTV panel** (`/security/cctv`).
**Current system state:** the console has a camera **registry** and a **stub** VMS adapter (Genetec/Milestone class; `wired: False`). **No live or recorded video is connected.** Each "view" action is logged but shows a placeholder. This SOP governs today's registry and logging, and any future live integration.

Registered cameras (synthetic): `CAM-ER-01` (ER triage hallway), `CAM-ER-02` (ambulance bay, exterior), `CAM-ICU-DESK` (ICU nursing station, staff area), `CAM-LOBBY-01` (main entrance), `CAM-PARK-01` (garage L1, exterior), `CAM-PED-HALL` (peds corridor, **not rooms**).

## 3. Privacy rules
1. **No cameras in patient rooms, bathrooms, changing areas, lactation rooms, or exam/treatment spaces** unless a separate clinically approved policy covers them (e.g., `[PLACEHOLDER: patient-safety observation policy]`) with consent and signage. The console **enforces** this: cameras classed `patient_room` are excluded from listings, and attempts to view them are denied and logged (`security.cctv.denied`).
2. Cameras cover public corridors, entrances, exteriors, and staff work areas only. Each camera has a documented purpose and privacy class (`public_corridor`, `exterior`, `staff_area`).
3. **No audio recording** unless counsel approves (state wiretap/eavesdropping laws).
4. Post signage at entrances and covered areas, worded per `[PLACEHOLDER: counsel]`.
5. Footage that shows patients may be **PHI** if RGH keeps it and it identifies individuals. The Privacy Officer decides how it is handled, and HIPAA Privacy/Security rules then apply (including physical safeguards, 45 CFR 164.310).
6. Do not use CCTV to monitor staff productivity or performance. Staff-conduct investigations need HR plus Privacy approval (§5.3).

## 4. Roles and access
| Role | Access | App permission |
|---|---|---|
| Security officers (`security` role) | Live view of registered cameras for active safety purposes | `security.cctv.view` |
| Security supervisor | Approves exports and retrospective review | process approval |
| Admin (`admin` role) | View, plus camera registry management (add/disable/classify) | `security.cctv.view`, `security.cctv.manage` |
| Privacy Officer | Approves any release outside Security; reviews access logs | n/a |
| Everyone else (incl. `ops_manager`, `cfo`, `analyst`, procurement roles) | **No CCTV access** | — |

The VMS itself (when connected) must use the same role groups through SSO, with MFA.

## 5. Procedure

### 5.1 Live viewing
1. Only on duty, only for safety and security: an active alert, patrol, or reported incident.
2. In the console, use **Security → CCTV**. Each view is written to `camera_access_log` and the hash-chained audit log (`security.cctv.view`).
3. Monitors must not be visible to the public.

### 5.2 Retrospective review and export
1. Request in `[PLACEHOLDER: form/ticket]`: requester, purpose, camera, and time window (smallest possible).
2. The security supervisor approves. **Requests involving patients or staff discipline also need the Privacy Officer, and HR for staff matters.**
3. Export in the VMS with a watermark/hash; store in `[PLACEHOLDER: evidence repository]`; record chain of custody.
4. **Law-enforcement requests:** route to `[PLACEHOLDER: General Counsel / Privacy Officer]`. Release only as legally permitted (e.g., subpoena, warrant, or a permitted HIPAA disclosure) and log the disclosure.
5. Patient or family requests: route to the Privacy Officer.

### 5.3 Camera registry changes
New cameras, moves, or reclassifications go through SOP-08 change management, with a Privacy Officer sign-off on the field of view, plus Facilities and Network (Z3 zone, firewall rules R40–R42).

## 6. Retention
Default retention `[PLACEHOLDER: e.g. 30 days]`, then automatic overwrite. Footage under legal hold or tied to an incident is kept per counsel. Access logs are kept **6 years** (proposed, in line with audit documentation).

## 7. Escalation
Unauthorized viewing, attempts on patient-room cameras, or footage leaks go to the Privacy Officer `[PLACEHOLDER: phone]` and follow SOP-05.

## 8. Records and monitoring
- `modules/data/security.sqlite` → `camera_access_log` (camera, user, role, timestamp, action)
- `modules/data/audit_log.jsonl` → `security.cctv.view` / `security.cctv.denied`
- Export and disclosure log; approvals
- **Monthly** review of the access log by the Privacy Officer: unusual hours, cameras viewed with no matching alert, repeated denials.

## 9. Review cycle
Annually; when cameras are added or moved; when live VMS integration is enabled.
