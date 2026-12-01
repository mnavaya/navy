# Morut Ops Console: Application Security Controls and Gaps

> **Status: UPDATED after remediation.** Version 0.2 · 2026-11-05 · Owner: `[PLACEHOLDER: Application Owner]`
>
> Section 1 = controls verified in code. Section 2 = gap register with **FIXED** / remaining items. Synthetic data only; close remaining gaps before real-data use.

## 1. What exists (verified in code)

| Area | Control in code | Where |
|---|---|---|
| Password storage | PBKDF2-HMAC-SHA256, 600,000 iterations, 16-byte random salt per user. `users.json` mode 600, git-ignored. Disabled users fail auth. Timing-safe miss path. Min length **15** on create/reset via CLI. | `scripts/access_control.py`, `scripts/users.py` |
| Roles | Base + extended: `requester`, `dept_head`, `finance_approver`, `security`. CLI `users.py` supports all roles, `--department`, `set-role`, `set-department`. | `permissions_ext.py`, `scripts/users.py` |
| Session versioning | Each user has `session_version`. Login stores it; every request re-loads `users.json` and clears the session if disabled, role changed, or version bumped. Disable / reset / set-role / set-department / disable-mfa bump the version. | `ui/app/session_security.py`, `modules/account_security.py`, `ui/app/main.py` |
| Cookie / bind | `https_only` from `MORUT_COOKIE_SECURE` (alias `RGH_COOKIE_SECURE`) (default **true** when `MORUT_ENV=prod`). `run.sh` binds **`127.0.0.1`** by default (`HOST` override). Prod fails closed if `MORUT_UI_SECRET` (alias `RGH_UI_SECRET`) unset. | `ui/app/main.py`, `ui/run.sh` |
| MFA / lockout / rate limit | Optional TOTP (`pyotp`). When `MORUT_REQUIRE_MFA=1`, roles `admin`/`cfo`/`finance_approver`/`security` must use MFA. Per-username lockout after 5 failures (15 min). Per-IP login rate limit (20/min). | `session_security.py`, `account_security.py` |
| CSRF | Token in session; required on all state-changing POSTs (forms + `X-CSRF-Token` for HTMX). Logout is **POST-only**. | `csrf_middleware.py`, `templates/base.html` |
| Authorization + audit | `audit.guarded` + HTTP 403. User-admin CLI actions write `modules.audit` (`users.create`, `set_role`, `disable`, …). | `modules/audit.py`, `scripts/users.py` |
| Procurement SoD | No self-approve; dept scoped; budget hard-stop; **>$5k** needs admin; **same user cannot approve more than one level** on one requisition. Supplier transmit stub. | `modules/procurement.py` |
| Security module | Panic / board / CCTV as before. **Background escalation loop** every 30s (FastAPI lifespan), independent of board being open. | `modules/security.py`, `ui/app/main.py` lifespan |
| API docs | `/docs` and `/redoc` disabled. | `main.py` |

## 2. Gap register

| # | Topic | Status | Notes |
|---|---|---|---|
| G1 | Cookie `https_only` / bind `0.0.0.0` | **FIXED** | `MORUT_COOKIE_SECURE` (alias `RGH_COOKIE_SECURE`) + default loopback bind in `run.sh` |
| G2 | Ephemeral `MORUT_UI_SECRET` (alias `RGH_UI_SECRET`) | **FIXED** (prod) | Fail closed when `MORUT_ENV=prod` and secret unset; still auto-generated in dev |
| G3 | Session not re-checked after disable/role change | **FIXED** | `session_version` + per-request resolve |
| G4 | No MFA / lockout / rate limit | **FIXED** | TOTP optional; enforced for privileged roles when `MORUT_REQUIRE_MFA=1`; lockout + rate limit |
| G5 | No CSRF; GET logout | **FIXED** | CSRF middleware + POST-only logout |
| G6 | `users.py` base roles only | **FIXED** | All extended roles + department + set-role |
| G7 | User admin not in hash-chained audit | **FIXED** | `audit.log_event` from `users.py` |
| G8 | Admin multi-level procurement approve | **FIXED** | `_deny_multi_level_approve` |
| G9 | Password min 12 | **FIXED** | CLI min length 15 |
| G10 | Panic notify / VMS stubs | **OPEN** | Compensating: SOP-01 primary phone/overhead; integrate later |
| G11 | Escalation only on board poll | **FIXED** | Lifespan background task every 30s |
| G12 | `/healthz` unauthenticated detail | **OPEN** | Compensating: firewall R08; optional harden later |
| G13 | No git repo in tree | **OPEN** | SOP-08 before go-live |

## 3. Operator notes

```bash
# Dev (default)
cd ui && ./run.sh                    # 127.0.0.1:8501, cookie Secure=0

# Prod-like
MORUT_ENV=prod MORUT_UI_SECRET=… MORUT_REQUIRE_MFA=1 MORUT_COOKIE_SECURE=1 ./run.sh

# MFA enroll (CLI)
MORUT_ADMIN_PASSWORD=… python3 scripts/users.py --as admin enroll-mfa admin
MORUT_ADMIN_PASSWORD=… python3 scripts/users.py --as admin confirm-mfa admin <code>
```

## 4. Data classification note

All current datasets are synthetic or de-identified. Before real data: update HIPAA risk analysis, close or formally accept remaining OPEN gaps, Privacy Officer approval. Audit `detail` must never contain PHI.


## Badge access (physical ACL note)
Badge readers for doors/areas are a future **physical ACL zone** (see network architecture). The Ops Console models places, badges, and tap events in-app today (`modules/badge_access.py`, UI `/badges`) with grant/deny auditing. Physical readers are not wired; treat reader networks as a restricted OT/physical-security VLAN in the architecture diagram when deployed. Env: `MORUT_ALLOW_BADGE_LOGIN` (alias `RGH_ALLOW_BADGE_LOGIN`, default on in dev).
