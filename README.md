# Morut Ops Console

Operations and finance console for **Morut**: the hospital, the **Adult Care Center** (a home-style residential care division) and a **Research & Innovation** tab for brainstorming and scouting ideas.

> **Synthetic data only. Decision support, not clinical advice.** Nothing here diagnoses anyone or replaces clinical judgment. All patients, residents, staff, users and figures are synthetic or de-identified. Boarding and walk-out (LWBS) dollar figures are EXAMPLE planning rates. High-risk bed allocations are only ever proposals until authorised staff approve them.

## Stack

FastAPI + Jinja2/HTMX + Plotly, SQLite stores, role-based permissions, CSRF protection and a hash-chained audit trail. Python 3.11+ (developed on 3.13).

## Modules

| Area | Where |
|---|---|
| Ops & beds, staffing, finance, market intel, forecasts, assistant | `ui/app`, `scripts/`, `finance/`, `market_intel/`, `predictive/`, `assistant/` |
| Adult Care Center (residents, staffing, daily life, billing, family, incidents) | `modules/adult_care.py`, `/acc` — see `docs/ADULT_CARE_CENTER.md` |
| Research & Innovation (idea board, watchlist, innovation briefs, watchlist CLI) | `modules/research.py`, `scripts/research_add.py`, `/research` — see `docs/RESEARCH_INNOVATION.md` |
| Badge access (doors + console login) | `modules/badge_access.py` — see `docs/BADGE_ACCESS.md` |
| Procurement, security/CCTV, quality, workforce, sustainability, interop | `modules/` |
| Roles & permissions, users | `docs/PERMISSIONS.md`, `docs/USERS.md` |
| Security architecture, SOPs | `docs/security/`, `docs/sops/` |
| Power BI project | `powerbi/` |

## Quick start

```bash
git clone https://github.com/mnavaya/navy.git && cd navy

# 1. Create local demo logins (random passwords, written to .secrets/, which is git-ignored)
export PYTHONPATH=$PWD
python3 -m venv ui/.venv && ui/.venv/bin/pip install -r ui/requirements.txt
ui/.venv/bin/python scripts/users.py seed-demo            # admin, cfo_demo, ops_demo, analyst_demo
ui/.venv/bin/python modules/seed_procurement_users.py     # procurement demo users + procurement DB

# 2. Run
ui/run.sh                                                  # http://127.0.0.1:8501
```

Passwords are generated locally the first time you seed and stored in `.secrets/demo_passwords.txt` (mode 600). They are never committed and never printed. Open that file locally to log in. Badge PINs (random per badge, only for high-privilege demo badges) are generated the same way into `.secrets/demo_badge_pins.txt` when badge tables initialise. To add more users: `python3 scripts/users.py --as admin create <user> <role> --generate`.

SQLite databases (`modules/data/*.sqlite`, including the Adult Care Center seed of residents, beds and waitlist) and the audit log are created on first use and are git-ignored.

The synthetic CSV datasets in the repo root can be regenerated with `python3 scripts/generate_data.py`.

## Environment variables

| Variable | Meaning |
|---|---|
| `MORUT_ENV` | `dev` (default) or `prod`. `prod` refuses to start without `MORUT_UI_SECRET` and turns Secure cookies on. |
| `MORUT_UI_SECRET` | Session-signing key. Generated per run if unset; set it for stable sessions. |
| `MORUT_COOKIE_SECURE` | `1` marks cookies Secure (HTTPS only; plain-HTTP login will fail). Default `0` in dev, `1` in prod. |
| `MORUT_ALLOW_BADGE_LOGIN` | `1` allows badge/PIN login (default `1` in dev). Set `0` to disable for any exposed deployment. |
| `MORUT_REQUIRE_MFA` | `1` requires MFA. |
| `MORUT_ADMIN_PASSWORD` | Lets `scripts/users.py --as admin ...` run non-interactively. |
| `PORT`, `HOST` | Bind address (default `127.0.0.1:8501`). |

Legacy `RGH_*` aliases are still read for backwards compatibility.

## Tests

```bash
export PYTHONPATH=$PWD
ui/.venv/bin/python -m pytest -q        # 121 tests
```

To add a research watchlist item from the command line (creates and seeds the database if needed, skips duplicates, JSON on stdout, actor `research-bot`):

```bash
export PYTHONPATH=$PWD
ui/.venv/bin/python scripts/research_add.py add --title "..." --source-url "https://..." \
  --summary "..." --tags "open-model, news" --relevance "..." --evidence "news" --seen-via "..."
ui/.venv/bin/python scripts/research_add.py list --since 2026-12-01
ui/.venv/bin/python scripts/research_add.py exists --source-url "https://..."
# equivalent: python -m modules.research add|list|exists ...
```

## Safety notes

- Do not expose the app publicly without HTTPS, a strong `MORUT_UI_SECRET`, rotated demo passwords and badge login off.
- Never commit `.secrets/`, `users.json`, databases or logs. `.gitignore` excludes them.
- Add real data only after a proper privacy and security review; this project is a synthetic demo.
