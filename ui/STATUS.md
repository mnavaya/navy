# UI status — Morut ops console (2026-11-05 CT)

URL: http://127.0.0.1:8501 · `./run.sh`

## Branding
- Product renamed to **Morut** / Morut Ops Console (was Riverside General / RGH).
- Env vars prefer `MORUT_*` with `RGH_*` aliases.

## Procurement
- Backend: `modules/procurement.py` (SQLite `modules/data/procurement.sqlite`)
- Seed: `modules/seed_procurement_users.py`

## Security & Safety
- Backend: `modules/security.py` (SQLite `modules/data/security.sqlite`)
- User: security_demo (role security)

## Badge Access (new)
- Backend: `modules/badge_access.py` (SQLite `modules/data/badge_access.sqlite`)
- UI: `/badges`, `/badges/log`; badge login on `/login`
- Demo badge IDs in `docs/USERS.md`; PINs only in `.secrets/demo_badge_pins.txt`
- Env: `MORUT_ALLOW_BADGE_LOGIN=1` (default on in dev)

## Screenshots
`ui/screenshots/40_morut_badge_login.png`, `41_morut_badges_places.png`, `42_morut_badge_access_log.png`
