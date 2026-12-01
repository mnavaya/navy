# Morut Adult Care Center

A residential adult care home division: a home first, with de-identified operational records. This is a synthetic demonstration, not a clinical record or decision system. Never enter real names, contact details, medical information or identifying free text.

## Pages

The **Adult Care Center** navigation tab opens `/acc` (occupancy, waitlist, caregiver gaps, open incidents, activities and permission-filtered outstanding balances).

- `/acc/residents`: resident roster, rooms/beds, waitlist, admission, room moves and move-outs. IDs use `ACC-0001`, rooms `HOME-01`. Admissions/moves take effect immediately; future effective dates are rejected. Room capacity is checked within a serialized transaction.
- `/acc/staffing`: de-identified caregiver roster (`CG-001`), day/evening/night shifts, scheduling/cancellation and shortage warnings. Care aides and nurses count toward the **example** 1:6 ratio; cooks and activities coordinators do not. This is not a legal minimum or clinical recommendation. Shift windows are operational labels, not clock-hour attendance records.
- `/acc/daily`: dated activities, menus/preferences and staff-defined personal-care tasks, including who completed each task and when. Preferences are operational flags, not clinical diet orders. Tasks do not prescribe care.
- `/acc/billing`: monthly fees (USD, integer cents), one invoice per resident/month, received payments, balances and arrears. Overpayments and non-positive amounts are rejected. Arrears means a positive balance with due date before the selected date. No online payments, card collection or charging.
- `/acc/family`: staff-only visit booking/log and append-only family update notes. Family references are `FAM-001`, never real names. Visits move booked → arrived → completed, or booked → cancelled. A resident cannot have two open visits at exactly the same time. Notes are not sent externally.
- `/acc/incidents`: falls, near misses, environment and other incidents; strict raised → acknowledged → responding → resolved progression with staff notes and lifecycle history. A conditional link opens the existing Security & Safety board. There is no automatic emergency dispatch, alert duplication or notification integration.

Schedule date filtering uses America/Chicago (CST/CDT). Occupancy, open incidents and invoices are current records, **not historical snapshots**. Daily schedules are not automatically regenerated; the seed date is visible so stale demonstration data is not mistaken for live activity.

## Permissions

| Role | View | Manage residents/staff/daily | Billing | Family | Incidents |
|---|---|---|---|---|---|
| admin | yes | yes | yes | yes | yes |
| acc_manager | yes | yes | yes | yes | yes |
| ops_manager | yes | yes | no | no | yes |
| cfo / finance_approver | yes | no | yes | no | no |
| security | yes | no | no | no | yes |
| analyst / requester / dept_head | no | no | no | no | no |

Permission keys: `acc.view`, `acc.manage`, `acc.billing`, `acc.family`, `acc.incidents`, defined in `modules/permissions_ext.py`. Fee changes require billing permission. Creating a waitlist record captures a starting fee, but non-finance roles cannot read existing fees or balances. The new `acc_manager` role is available through the existing `scripts/users.py` role management CLI and lands at `/acc` after login. No new account/password is created. Existing `admin` can view all pages; `ops_demo` sees operations but not billing/family, and `cfo_demo` sees billing but not family/incident notes.

Both route and service layers gate access. Unauthorized pages/mutations return 403 (anonymous requests redirect to login). All form writes use the application's existing session/CSRF middleware. Restricted data is omitted from the service result, not merely hidden in HTML. The intelligence assistant accepts “Adult care center summary”, “Adult care billing balances”, etc.; results are aggregate only, permission-filtered, and cite the SQLite store. Individual IDs and clinical questions are refused.

## Store and audit

`modules/data/adult_care.sqlite`, created on first access, contains:

- `rooms`, `residents`, `caregivers`, `shifts`
- `activities`, `meals`, `tasks`
- `invoices`, `payments`
- `visits`, `updates`
- `incidents`, `incident_events`
- `metadata` (one-time seed marker), `events` (append-only hash-chained journal)

Foreign keys are enabled. Mutations and their local audit entries commit together under `BEGIN IMMEDIATE`, protecting against concurrent overbooking/overpayment. Audit entries record actor, timestamp, action, resource, selected de-identified references, and a digest of the submitted payload (excluding CSRF). Restricted note contents are not copied into general audit records. The incident view displays journal verification for managers; `verify_journal(user)` detects changed, removed or reordered journal entries. This detects tampering; it is not an externally anchored/WORM ledger and does not prevent a filesystem administrator from rewriting an entire chain. Access allow/deny records also use the existing shared hash-chained audit log.

Initial synthetic seed: 16 beds, 12 active residents, 2 waitlisted, 5 caregiver-role records, dated shifts/activities/meals/tasks, sample invoices/receipts, one visit/update and one open incident. Seeding is idempotent, never a daily reset. Do not delete an operational database to refresh a demo.

## Verification

```sh
ui/.venv/bin/python -m pytest -q
ui/.venv/bin/python -m pytest modules/tests/test_adult_care.py -q
bash ui/run.sh  # 127.0.0.1:8501 by default
```

Tests isolate the database/audit path, cover workflow validation, concurrent capacity protection, role separation, CSRF, all seven full-app pages, journal tampering and assistant refusals. No real credential is needed for automated integration tests.

## Follow-ups before production

Qualified leadership must define staffing targets, local care-home regulations and actual admission/care policies. Add agreed workflows for record corrections/cancellations, resident preferences/fee effective dates, recurring monthly invoice generation, shift windows/attendance and visit durations, pagination, backups, journal anchoring and real-data privacy/retention controls. Activity/meal/task creation is currently manual; there is no resident/family portal, clinical automation, HOD email delivery or external messaging. Existing morning brief routines remain untouched.
