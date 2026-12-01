# Badge Access (Morut)

Synthetic module for **physical place** access control and **badge console login**.

## Model
- **Places** — doors/areas with `zone_level` (`public` / `staff` / `restricted` / `high-security`), `min_clearance` (0–3), optional `required_roles`, `active`.
- **Badges** — `badge_id` (UID), linked `username`, clearance, status (`active` / `lost` / `revoked`), optional PIN hash, `issued_at` / `last_seen`.
- **Events** — each tap records grant/deny + reason to SQLite (`modules/data/badge_access.sqlite`) and the hash-chained audit log.

## Grant rules
1. Place must be active and known.
2. Badge must be `active` (lost/revoked/unknown → deny).
3. Badge clearance ≥ place `min_clearance`.
4. If place lists `required_roles`, the badge holder's role must be in that list.

## Console login
- Login page alternate path: Badge ID + optional PIN.
- PIN required when the mapped user role is high-privilege (`admin`, `cfo`, `finance_approver`, `security`) or the badge has a PIN on file.
- Same session payload + MFA rules as password login.
- `MORUT_ALLOW_BADGE_LOGIN` (alias `RGH_ALLOW_BADGE_LOGIN`); default on when unset.

## Permissions
`badges.view`, `badges.manage`, `badges.simulate`, `places.manage`, `access_log.view` — see `PERMISSIONS.md`.

## UI
`/badges` — places, registry, simulate tap, recent log. `/badges/log` — fuller log.

## Demo
Seed runs on `init_db()`. Badge IDs: `docs/USERS.md`. Panic/security module stays separate.

## Related SOP
SOP-04 §8 (badge provisioning) · app-security-controls (badge login / future reader zone).
