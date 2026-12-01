# SOP-01 Emergency Codes & Panic Button Response

> **Status: DRAFT for organizational review — not approved for operational use.**
> SOP ID: MORUT-SOP-01 · Version 0.1 · Prepared 2026-11-04 · Owner: `[PLACEHOLDER: Director of Security / Emergency Management]` · Approvers: `[PLACEHOLDER: CNO]`, `[PLACEHOLDER: Emergency Management Committee chair]` · Effective: `[PLACEHOLDER]`

## 1. Purpose
Set out how RGH staff raise, acknowledge, respond to, and close emergency codes using the hospital's primary emergency channels and the Ops Console **Security & Safety** module (panic alert, alert board, incident record). The module **supports** coordination and record-keeping. It does **not** replace overhead paging, the emergency phone line, hardware panic buttons, or 911.

## 2. Scope
All RGH workforce members, contractors, and volunteers, in all wards and public areas the module covers (W-ICU, W-HDU, W-ER, W-MSA, W-MSB, W-PED, W-SUR, W-CAR, W-ORT, W-ISO, Main Lobby, Parking Garage) and any area added later.

Codes configured in the module (`modules/security.py`). They are operational routing labels only:

| Code | Meaning | Default severity |
|---|---|---|
| Code Grey | Aggressive / combative person | high |
| Code Silver | Weapon / active threat | critical |
| Code Red | Fire | critical |
| Code Pink | Infant / child abduction | critical |
| Code Orange | External disaster / hazmat | high |
| Code Blue | Medical emergency **response routing only**. The system gives **no clinical advice**. | high |

Code names and colors differ between facilities and states. RGH's final code set must be confirmed by `[PLACEHOLDER: Emergency Management Committee]` and kept consistent with the hospital Emergency Operations Plan (CMS emergency preparedness CoP, 42 CFR 482.15).

## 3. Roles

| Role | Responsibility | App permission |
|---|---|---|
| Any staff member | Raise the code through the **primary channel** first, then log a panic alert in the app if it is safe to do so | `security.raise` (all signed-in roles) |
| Security desk operator (24/7) | Keep the Alert Board open; acknowledge, dispatch, update status | `security.board`, `security.respond`, `security.resolve` (`security` role) |
| House supervisor / Ops manager | Incident command for the shift; may acknowledge and resolve | `ops_manager` |
| Code team leads (Blue/Red/etc.) | Clinical and fire response under their own clinical protocols, which sit **outside** this system | n/a |
| Incident Commander | Activates the Hospital Incident Command System (HICS) for Code Orange/Silver as the EOP sets out | `[PLACEHOLDER]` |
| Admin | Account and system support; may act on alerts | `admin` |

## 4. Procedure

### 4.1 Raise (staff member)
1. **Make sure you and others are safe.** For Code Silver: run/hide/fight per training and call **911**, then the internal line.
2. **Activate the primary channel immediately:** dial the internal emergency number `[PLACEHOLDER: e.g. x-____]`, press the hardware panic button where one is installed, and/or follow the overhead paging protocol. *The app's notification adapter (SMS/pager/overhead) is a stub and does NOT send anything (`notify_stub`, `wired: False`).*
3. If it is safe, open **Security → Raise alert** in the Ops Console. Select the ward and code, add a precise location (room/corridor/landmark), and add a brief non-clinical detail. **Do not enter patient names, MRNs, or clinical details.**
4. Submit. The app creates an alert ID (`ALT-XXXXXXXX`) and writes it to the hash-chained audit log.

### 4.2 Acknowledge and dispatch (security desk)
1. The Alert Board (`/security`) must be **open and polling at the security desk 24/7**. Escalation flags are only evaluated while the board is polling.
2. Acknowledge new alerts at once (target: under 1 minute; `[PLACEHOLDER: confirm target]`). Alerts left unacknowledged for **3 minutes** are flagged **ESCALATED** on the board.
3. Dispatch responders by radio/phone (`[PLACEHOLDER: radio channel]`). Mark the alert **Responding** when a responder is en route.
4. For Code Silver/Pink/Red/Orange, notify the house supervisor and the Incident Commander (`[PLACEHOLDER: phone]`). Start lockdown, evacuation, or Code Pink exit-monitoring procedures as the EOP directs.

### 4.3 Escalated alert (not acknowledged within 3 minutes)
1. Any board user who sees **ESCALATED** calls the security supervisor `[PLACEHOLDER: phone]` and the house supervisor `[PLACEHOLDER: phone]` directly.
2. If security cannot be reached within `[PLACEHOLDER: 2]` minutes, the house supervisor takes command and calls 911 if the threat is active.

### 4.4 Resolve and document
1. When the scene is safe, a `security`, `ops_manager`, or `admin` user selects **Resolve** and enters incident notes: actions taken, agencies involved, injuries yes/no (no clinical details), property damage, and the follow-up owner.
2. The app records timestamps for raised → acknowledged → responding → resolved, plus the derived minutes for each.
3. File the organizational incident report in `[PLACEHOLDER: incident reporting system]` within `[PLACEHOLDER: end of shift]`, and reference the alert ID.
4. Code Silver, Pink, or any event with injury: hold a debrief within `[PLACEHOLDER: 72 h]`.

### 4.5 False or accidental alerts
Acknowledge, confirm with the person who raised it by phone, then resolve with the note "False alarm — confirmed with [role]". Never delete an alert. Repeated misuse goes to the manager for retraining.

## 5. Escalation contacts
| Level | Contact | Number |
|---|---|---|
| 1 | Security desk | `[PLACEHOLDER]` |
| 2 | Security supervisor on duty | `[PLACEHOLDER]` |
| 3 | House supervisor / Administrator on call | `[PLACEHOLDER]` |
| 4 | Incident Commander / Emergency Management | `[PLACEHOLDER]` |
| External | 911 · Fire · Police non-emergency `[PLACEHOLDER]` | |

## 6. Records
- `modules/data/security.sqlite`: `alerts` and `alert_events` (full lifecycle per alert)
- `modules/data/audit_log.jsonl`: `security.alert.*` events (hash-chained)
- Organizational incident report and debrief minutes
- Retention: `[PLACEHOLDER: per records schedule; recommend ≥ 6 years]`

## 7. Training and testing
New-hire orientation, plus a refresher every `[PLACEHOLDER: 12]` months. Drills follow the EOP testing program (42 CFR 482.15 requires training and testing). Include at least one drill per quarter that uses the in-app panic alert so acknowledgement times can be measured.

## 8. KPIs (from alert metrics)
Median and 90th-percentile `ack_minutes`, `respond_minutes`, and `resolve_minutes` by code and ward. Count of escalated alerts. These are reviewed monthly by the Security Director.

## 9. Review cycle
Annually, after any real Code Silver/Pink event, after drills that find problems, and whenever the module changes (SOP-08).
