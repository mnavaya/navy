# Permissions matrix (Morut synthetic ops/finance)

Source of truth: `scripts/access_control.py` (`PERMISSIONS`) plus `modules/permissions_ext.py`. Power BI equivalent: `powerbi/RGH-Ops-Finance/rls-roles.md` (section "App roles"; folder path unchanged).

| Permission | admin | cfo | ops_manager | analyst |
|---|:-:|:-:|:-:|:-:|
| finance.read / finance.cfo_brief | – | ✅ | – | ✅ (read-only) |
| ops.summary.read (daily KPIs) | – | ✅ | ✅ | ✅ |
| ops.detail.read (ER/OPD/wait detail) | – | – | ✅ | ✅ |
| beds.read | – | – | ✅ | ✅ |
| beds.allocate | – | – | ✅ | – |
| **beds.approve_high_risk** | – | – | ✅ | – |
| staffing.read | – | – | ✅ | ✅ |
| staffing.edit | – | – | ✅ | – |
| market_intel.read.all (competitor, payer, supply) | – | ✅ | – | ✅ |
| market_intel.read.demand | – | ✅ | ✅ | ✅ |
| market_intel.read.regulatory | – | ✅ | ✅ | ✅ |
| market_intel.run (refresh digest) | ✅ | ✅ | – | – |
| users.manage | ✅ | – | – | – |

### Extended (procurement / security / badges)

| Permission | admin | security | ops_manager | others |
|---|:-:|:-:|:-:|---|
| badges.view / access_log.view | ✅ | ✅ | ✅ | – |
| badges.manage / badges.simulate / places.manage | ✅ | ✅ | – | – |
| security.board / respond / resolve | ✅ | ✅ | ✅ | – |
| security.cctv.view | ✅ | ✅ | – | – |

### Research & Innovation

| Permission | admin | cfo | ops_manager | all other roles |
|---|:-:|:-:|:-:|:-:|
| research.view (idea board, watchlist, briefs) | ✅ | ✅ | ✅ | ✅ |
| research.contribute (submit, vote, comment, add watchlist items) | ✅ | ✅ | ✅ | ✅ |
| research.manage (status changes, impact/effort scores, owner, journal verification) | ✅ | ✅ | ✅ | – |

See `docs/RESEARCH_INNOVATION.md`.

Notes: admin manages accounts only for base data perms (least privilege) but holds extended audit/procurement/security/badge manage keys. Analyst is read-only on finance/ops, never approves. Disabled users fail authentication. Passwords: PBKDF2-HMAC-SHA256, 600k iterations. Demo passwords in `.secrets/demo_passwords.txt` only.
