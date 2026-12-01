# SOP-05 Security Incident & Data Breach Response

> **Status: DRAFT for organizational review — not approved for operational use. Not legal advice. Legal counsel must review this procedure before adoption.**
> SOP ID: MORUT-SOP-05 · Version 0.1 · Prepared 2026-11-04 · Owner: `[PLACEHOLDER: CISO]` · Co-owner: `[PLACEHOLDER: Privacy Officer]` · Approvers: `[PLACEHOLDER: CEO]`, `[PLACEHOLDER: General Counsel]` · Effective: `[PLACEHOLDER]`

## 1. Purpose
Set out how RGH detects, contains, investigates, and recovers from information-security incidents affecting the Ops Console and connected systems. Also set out how RGH decides whether an incident is a **breach of unsecured PHI** that requires notification under the HIPAA Breach Notification Rule (45 CFR 164.400–414). Meets HIPAA security incident procedures (45 CFR 164.308(a)(6)) and follows NIST SP 800-61 Rev. 3 and the CISA #StopRansomware response checklist.

## 2. Scope
Suspected or confirmed: unauthorized access or disclosure, account compromise, malware/ransomware, audit-log tampering (`audit.verify()` fails), data exfiltration, lost or stolen devices, misdirected reports or exports, and vendor/business-associate incidents.
**Current data note:** the Ops Console holds **synthetic, de-identified** data. Most incidents limited to it will not involve PHI. **The Privacy Officer, not the responder, makes that call** and documents it.

## 3. Roles
| Role | Responsibility | Contact |
|---|---|---|
| Anyone | Report suspected incidents immediately; do not investigate alone; do not delete anything | Service desk `[PLACEHOLDER]` |
| Incident Response Lead | Runs triage, containment, evidence, and recovery | `[PLACEHOLDER: name/phone]` |
| CISO | Declares the incident and its severity; executive liaison | `[PLACEHOLDER]` |
| Privacy Officer | Runs the PHI breach risk assessment and notification decisions | `[PLACEHOLDER]` |
| General Counsel / outside counsel | Privilege, law enforcement, state law, regulators | `[PLACEHOLDER]` |
| Communications | Holding statements, media notice | `[PLACEHOLDER]` |
| Application owner (Ops Console) | App-specific containment (§5.2) | `[PLACEHOLDER]` |
| Clinical leadership / Incident Commander | Patient-safety impact; downtime procedures (SOP-07) | `[PLACEHOLDER]` |
| Cyber insurer / IR retainer | `[PLACEHOLDER: policy no., hotline]` | |

## 4. Severity
| Level | Examples | Response |
|---|---|---|
| SEV-1 | Ransomware; confirmed PHI exfiltration; clinical systems affected; audit-chain tampering | Page the IR Lead and CISO at once; consider HICS activation; out-of-band communications |
| SEV-2 | Compromised privileged account; malware contained to one host; possible PHI exposure | IR Lead within `[PLACEHOLDER: 1 h]` |
| SEV-3 | Single-user phishing click with no follow-on activity; policy violation | Next business day |

## 5. Procedure (NIST SP 800-61r3 / CISA checklist aligned)

### 5.1 Detect and report
1. Sources include SIEM alerts, the failed `audit.verify()` P1, WAF/IdP anomalies, user reports, and vendor notices.
2. Open an incident record in `[PLACEHOLDER: IR tracker]`: time detected (America/Chicago), reporter, systems, initial facts. **The clock for HIPAA "discovery" may already be running (see §6.2).**

### 5.2 Contain (Ops Console specifics)
- **Account compromise:** disable the account (`scripts/users.py --as <admin> disable <user>`), then **rotate `MORUT_UI_SECRET` (alias `MORUT_UI_SECRET`) and restart** to end all sessions (G3). Reset passwords; review the user's `audit_log.jsonl` events.
- **Suspected host compromise:** isolate the host at the switch or firewall (block R04 so the proxy stops forwarding to 8501). Snapshot or image before rebuilding. Use **out-of-band communications** (phone) so attackers watching email or chat are not alerted (CISA).
- **Ransomware:** isolate affected systems; take the network segment offline at the switch if several systems are affected; do not power off unless isolation is impossible (power-off loses memory evidence) (CISA). Start downtime procedures (SOP-07).
- **Audit tampering:** copy the log as-is (do not "fix" it). Record the `verify()` output (`first_bad_seq`, `error`). Compare against off-host replicas and the anchored `head_hash`.

### 5.3 Preserve evidence
Keep firewall, WAF, IdP, app, and audit logs; `users.json`; the SQLite DBs; memory and disk images as appropriate. Keep chain-of-custody records. Store hashes of collected artifacts.

### 5.4 Eradicate and recover
Rebuild from known-good images and offline backups (architecture §8). Restore data, then run `audit.verify()` on restored logs. Rotate secrets (`MORUT_UI_SECRET` (alias `MORUT_UI_SECRET`), demo/admin passwords, service credentials). The CISO approves return to service.

### 5.5 Report externally (as advised by counsel)
Consider: the FBI field office `[PLACEHOLDER]` / IC3 (https://www.ic3.gov/), CISA (https://www.cisa.gov/report), Health-ISAC if a member, the cyber insurer, and business associates or vendors. **A law-enforcement request to delay notification is handled under 45 CFR 164.412.** Get it in writing, or document an oral request and limit it to 30 days unless a written statement follows.

### 5.6 Post-incident
Lessons-learned meeting within `[PLACEHOLDER: 14 days]`; corrective actions tracked; update this SOP, the firewall rules, and the architecture.

## 6. HIPAA breach determination and notification
*(Applies when the incident involves PHI. Source: 45 CFR Part 164 Subpart D and the HHS Breach Notification Rule page; see `docs/security/references.md`.)*

### 6.1 Is it a breach? (Privacy Officer)
1. Was there an acquisition, access, use, or disclosure of PHI **not permitted** by the Privacy Rule? If not, it is not a breach. Document why.
2. Does one of the three **exceptions** in 164.402 apply? (Unintentional good-faith access by a workforce member within the scope of authority; inadvertent disclosure between authorized persons; or a good-faith belief that the recipient could not retain the information.)
3. Was the PHI **unsecured**? PHI encrypted or destroyed per HHS guidance is not "unsecured", and notification is not required.
4. Otherwise, a breach is **presumed** unless a documented **four-factor risk assessment** shows a low probability of compromise:
   1. Nature and extent of the PHI, including identifiers and likelihood of re-identification
   2. The unauthorized person who used it or received it
   3. Whether the PHI was actually acquired or viewed
   4. Extent of mitigation
5. Record the decision, rationale, and evidence. **The covered entity carries the burden of proof** (164.414).

### 6.2 Discovery date
A breach is treated as discovered on the first day it is known to RGH, **or would have been known by exercising reasonable diligence**, to any workforce member or agent other than the person who committed it (164.404(a)(2)). Log this date in the incident record.

### 6.3 Notification timelines

| Recipient | Requirement | Deadline |
|---|---|---|
| **Affected individuals** (164.404) | Written notice by first-class mail, or email if the individual agreed. Substitute notice if contact information is insufficient: for 10 or more people, a website posting for 90 days or major print/broadcast media, plus a toll-free number active for 90 days. | **Without unreasonable delay and no later than 60 calendar days after discovery** |
| **Media** (164.406) | If the breach involves **more than 500 residents of a State or jurisdiction**: prominent media outlets serving that area | Same 60-day limit |
| **HHS Secretary** (164.408) | **500 or more individuals:** at the same time as individual notice (within 60 days) via the OCR portal https://ocrportal.hhs.gov/ocr/breach/. **Fewer than 500:** keep a log and report **within 60 days after the end of the calendar year** of discovery. | as stated |
| **Business associate → RGH** (164.410) | A BA must notify RGH, identifying affected individuals where possible | Without unreasonable delay, **no later than 60 days** after the BA's discovery |
| **State regulators / AG** | Per applicable state law, which may be stricter or faster | `[PLACEHOLDER: counsel to confirm for state(s)]` |

60 days is an **outer limit**, not a target. Notify as soon as the facts allow.

### 6.4 Content of individual notice (164.404(c))
A brief description of what happened, including the breach date and discovery date if known; the types of PHI involved; steps individuals should take to protect themselves; what RGH is doing to investigate, mitigate, and prevent recurrence; and contact procedures, including a toll-free number, email, website, or postal address. Write in plain language.

## 7. Escalation
SEV-1 goes to the CEO and board chair `[PLACEHOLDER]` within `[PLACEHOLDER: 2 h]`. Any likely breach of 500 or more individuals goes to the CEO, General Counsel, and Communications the same day.

## 8. Records (retain at least 6 years: 164.316(b)(2), 164.530(j))
Incident record and timeline; evidence log and chain of custody; breach risk assessment (including "not a breach" decisions); copies of all notices and proof of delivery; HHS submissions and the annual small-breach log; law-enforcement delay requests; lessons-learned report; workforce sanctions applied (164.530(e)).

## 9. Training and testing
Annual tabletop exercise (ransomware plus breach-notification scenario). CISA offers tabletop exercise packages. Responders get annual training.

## 10. Review cycle
Annually, after every SEV-1/SEV-2 incident, and when HHS finalizes changes to the Security Rule (the January 2025 NPRM is **still proposed** as of this draft).
