# SOP-04 User Access Provisioning, Deprovisioning & Periodic Access Review

> **Status: DRAFT for organizational review — not approved for operational use.**
> SOP ID: MORUT-SOP-04 · Version 0.1 · Prepared 2026-11-04 · Owner: `[PLACEHOLDER: IAM Manager / Application Owner]` · Approvers: `[PLACEHOLDER: CISO]`, `[PLACEHOLDER: Privacy Officer]`, `[PLACEHOLDER: HR Director]` · Effective: `[PLACEHOLDER]`

## 1. Purpose
Grant Morut Ops Console access on least privilege, remove it promptly when no longer needed, and review it regularly. This supports HIPAA workforce security and information access management (45 CFR 164.308(a)(3)–(4)), unique user identification and emergency access (164.312(a)(2)(i)–(ii)), person/entity authentication (164.312(d)), and the HPH CPG goal "Revoke Credentials for Departing Workforce Members".

## 2. Scope
All Ops Console accounts: base roles `admin`, `cfo`, `ops_manager`, `analyst`; extended roles `requester`, `dept_head`, `finance_approver`, `security`. Also any SSO/ZTNA group that gates the console. Demo accounts (`*_demo`, `admin`) are covered in §6.

## 3. Roles
| Role | Responsibility |
|---|---|
| Requesting manager | Submits the access request with role and business justification; confirms the department for procurement roles |
| Data/role owner | Approves: CFO for `cfo`/`finance_approver`; Director of Patient Flow for `ops_manager`; Supply Chain Director for `requester`/`dept_head`; Security Director for `security`; CISO for `admin` |
| App administrator (`admin` role) | Carries out the change. **Cannot approve their own request or their own access.** |
| HR | Sends joiner/mover/leaver events (same day for terminations) |
| Reviewer (each role owner) | Periodic access certification |
| Privacy/Security Officer | Oversight; signs off on the review |

## 4. Role catalogue (summary; source of truth is code)
See `docs/PERMISSIONS.md`, `modules/README.md`, and `modules/permissions_ext.py`. Key separations:
- `admin` manages accounts and cannot read the ops, finance, beds, or staffing data views. In the extended permissions, `admin` does hold: audit read/verify, price-transparency and sustainability reads, procurement read/dashboard, **all procurement approval levels** (see SOP-02 §4.6), and the security board, response, and CCTV permissions. Treat `admin` as a highly privileged role.
- `analyst` is read-only and **never approves**.
- Only `ops_manager` can approve high-risk bed allocations.
- `workforce.flags.read` (staff-level fatigue flags) is limited to `ops_manager`.
- CCTV view is limited to `admin` and `security`.

## 5. Procedure

### 5.1 Provisioning (joiner / new access)
1. The manager submits a request in `[PLACEHOLDER: ticketing system]`: user, role, department (procurement roles), justification, end date for temporary access.
2. The role owner approves. **Privileged roles** (`admin`, `security`, `cfo`, `finance_approver`) also need CISO approval.
3. Confirm the user has finished HIPAA/security training `[PLACEHOLDER: LMS]` and signed the acceptable use agreement.
4. The admin creates the account:
   - Base roles: `python3 scripts/users.py --as <admin> create <username> <role> --generate`. The password is shown once; deliver it through `[PLACEHOLDER: secure channel]` and require a change at first use (process control; the app does not force it).
   - Extended roles and department: **there is no controlled CLI yet** (app-security-controls G6). Until one exists, a manual `users.json` change needs **two people** (admin plus a second IT staff member). Record the file's SHA-256 before and after in the ticket.
   - When SSO is in front, add the user to the matching IdP group `[PLACEHOLDER]`.
5. Test with `python3 scripts/users.py check <user> <permission>` for base permissions, or `modules.permissions_ext.can` for extended ones. Record the result in the ticket.
6. Usernames must be **unique per person**. **No shared accounts.**

### 5.2 Change (mover)
1. Role changes need a new request and approval. Remove the old role's access the same day the new role starts.
2. **The user must sign out and back in.** Sessions keep the role from login for up to 8 hours (G3).

### 5.3 Deprovisioning (leaver)
| Trigger | Target time |
|---|---|
| Involuntary termination / security concern | **Immediately**, coordinated with HR at notification |
| Voluntary leaver | By end of the last working day |
| Contractor end date / temporary access expiry | On the end date |
| No login for `[PLACEHOLDER: 90]` days | Disable after notifying the manager |

Steps:
1. Disable the account: `python3 scripts/users.py --as <admin> disable <username>`. Disable the IdP/ZTNA account too.
2. **End open sessions (G3).** Disabling does not end a session that is already signed in. For involuntary or urgent removals, **rotate `MORUT_UI_SECRET` (alias `MORUT_UI_SECRET`) and restart the console**. This signs out all users, so announce it to the service desk. For routine leavers, rotating at the next maintenance window is acceptable `[PLACEHOLDER: confirm risk acceptance]`.
3. Reassign any procurement requisitions or approvals the user still holds. Close open alerts they own.
4. Delete the account only after the retention period. Disabled accounts keep the identity attributable in audit logs.
5. Record date/time, operator, and verification (`users.py login` fails) in the ticket.

### 5.4 Break-glass / emergency access
Sealed break-glass credentials are kept in `[PLACEHOLDER: vault]`, with two-person retrieval. Any use is reported to the CISO within `[PLACEHOLDER: 1 h]`. Rotate the password after every use, and review all actions in the audit log.

### 5.5 Periodic access review (certification)
| Population | Frequency (DRAFT) |
|---|---|
| Privileged: `admin`, `security`, `cfo`, `finance_approver`, `ops_manager` | **Quarterly** (CISA #StopRansomware recommends a quarterly audit of user and admin accounts) |
| All other roles | Semi-annually `[PLACEHOLDER]` |
| Demo / test accounts | Quarterly; must be disabled in any real-data environment |

Steps:
1. The admin exports the account list (`users.py --as <admin> list`) and the IdP group membership.
2. The admin pulls 90-day activity from the audit log (`audit.read_events`, admin only), including denied-access counts per user.
3. Each role owner certifies every user as keep, change, or remove, within `[PLACEHOLDER: 10 business days]`.
4. Removals happen within `[PLACEHOLDER: 2 business days]` (§5.3).
5. **SoD checks during review:** nobody holds conflicting roles. Look at procurement approval history for the same person appearing at more than one level (SOP-02 §6).
6. The Security Officer signs the review report.

## 6. Demo accounts
`admin`, `cfo_demo`, `ops_demo`, `analyst_demo`, `chef_demo`, `kitchen_head_demo`, `pharm_req_demo`, `pharm_head_demo`, `finance_demo` are **demo identities, not real people**. Their passwords are in `.secrets/demo_passwords.txt` (mode 600; never commit or print). **Before any real use:** disable all `*_demo` accounts, reset `admin` (`users.py reset admin --generate`), and destroy the demo password file securely.

## 7. Escalation
Access granted without approval, shared accounts, or a leaver still active go to the CISO `[PLACEHOLDER: phone]`. If there is suspected misuse, follow SOP-05.

## 8. Records
Access request and approval tickets; review reports with sign-off; `users.json` change hashes; audit log extracts. **Retain 6 years** (45 CFR 164.316(b)(2)).

Note: `scripts/users.py` actions are not written to the hash-chained audit log yet (G7), so the ticket is the record of authority.

## 9. Review cycle
Annually, and whenever roles or permissions change in code (`scripts/access_control.py`, `modules/permissions_ext.py`) through SOP-08.


## 8. Badge access (physical + console login)
Physical badges and badge-based console login are managed in the **Badge Access** module (`/badges`). See `docs/BADGE_ACCESS.md`.

| Action | Who |
|---|---|
| View places / access log | `admin`, `security`, `ops_manager` |
| Issue / revoke / report lost | `admin`, `security` |
| Simulate tap (demo) | `admin`, `security` |
| Edit place clearances | `admin`, `security` |

- Issue a badge with a unique badge UID, clearance level (0–3), and optional PIN for high-privilege roles (`admin`, `cfo`, `finance_approver`, `security`).
- Lost or revoked badges are denied at doors and for console login; audit both outcomes.
- Badge console login uses the same session + MFA rules as password login (`MORUT_ALLOW_BADGE_LOGIN`, default on in dev).
- Demo badge IDs are listed in `docs/USERS.md`. Demo PINs (if any) live only in `.secrets/demo_badge_pins.txt`.
