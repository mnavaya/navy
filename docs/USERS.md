# Users & login (Morut)

```bash
python3 scripts/users.py seed-demo                       # once, on empty store
python3 scripts/users.py --as admin list                 # prompts admin password (or MORUT_ADMIN_PASSWORD / RGH_ADMIN_PASSWORD)
python3 scripts/users.py --as admin create jdoe analyst --generate
python3 scripts/users.py --as admin disable jdoe | enable jdoe
python3 scripts/users.py --as admin reset jdoe --generate
python3 scripts/users.py login cfo_demo                  # test auth
python3 scripts/users.py check ops_demo beds.approve_high_risk
python3 tests/test_users.py
```

In code: `from scripts.access_control import authenticate, require; require(user, "beds.approve_high_risk")`.
See `PERMISSIONS.md` and `BADGE_ACCESS.md`.

## Demo badge IDs (console + doors)

| Badge ID | Username | Clearance | PIN required |
|---|---|:-:|:-:|
| BADGE-ADMIN-001 | admin | 3 | yes |
| BADGE-CFO-001 | cfo_demo | 2 | yes |
| BADGE-OPS-001 | ops_demo | 2 | no |
| BADGE-ANALYST-001 | analyst_demo | 1 | no |
| BADGE-SEC-001 | security_demo | 3 | yes |
| BADGE-CHEF-001 | chef_demo | 1 | no |
| BADGE-KITCHEN-001 | kitchen_head_demo | 1 | no |
| BADGE-PHARM-001 | pharm_req_demo | 2 | no |
| BADGE-PHARMH-001 | pharm_head_demo | 2 | no |
| BADGE-FIN-001 | finance_demo | 2 | yes |

Demo PINs for high-privilege badges are only in `.secrets/demo_badge_pins.txt` (never commit; never print in chat). Password login still works. Env: `MORUT_ALLOW_BADGE_LOGIN=1` (default on in dev; alias `RGH_ALLOW_BADGE_LOGIN`).
