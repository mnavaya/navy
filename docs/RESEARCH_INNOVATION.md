# Morut Research & Innovation

A place for the team to brainstorm, scout research and turn promising ideas into one-page briefs. It is a planning and learning tool on **synthetic / de-identified data only**. It never diagnoses, never recommends treatment and never approves clinical use of anything. Early or preclinical research items are not clinical guidance.

Origin: Morgan saw a LinkedIn post about Google's CellGemma and asked for a tab where the team can research things like it and come up with innovations.

## Pages and routes

The **Research & Innovation** navigation tab opens `/research`.

| Route | Method | Purpose | Permission |
|---|---|---|---|
| `/research` | GET | Idea board: KPIs by status, impact/effort Plotly chart, filters (search, status, division, category), priority-ranked table, submit form | `research.view` |
| `/research/watchlist` | GET | Research watchlist with search, evidence-level and tag filters; add form | `research.view` |
| `/research/ideas/{id}` | GET | Idea detail: comments, status history, linked research, score/status forms (managers) | `research.view` |
| `/research/ideas/{id}/brief` | GET | One-page innovation brief (`?format=md` downloads Markdown) | `research.view` |
| `/research/ideas` | POST | Submit an idea | `research.contribute` |
| `/research/ideas/{id}/vote` | POST | Toggle your vote (one per user) | `research.contribute` |
| `/research/ideas/{id}/comment` | POST | Add a comment | `research.contribute` |
| `/research/ideas/{id}/status` | POST | Move the status | `research.manage` |
| `/research/ideas/{id}/score` | POST | Set impact, effort and owner | `research.manage` |
| `/research/watchlist` | POST | Add a watchlist item | `research.contribute` |

All POSTs use the application's existing session/CSRF middleware. Anonymous requests redirect to login; missing permission returns 403. Both the route layer and the service layer (`modules/research.py`) check permissions, and denied attempts are written to the shared audit log.

## Idea board

- Fields: title, description, department/division (Hospital operations, Finance, Adult Care Center, Security & safety, Workforce, Procurement, Cross-division), category (AI/ML, operations, finance, clinical-support, security, patient/resident experience), owner (a role or team, not a person's contact details), impact 1–5, effort 1–5, votes, comments.
- Status flow: **Idea → Exploring → Pilot candidate → Adopted**, with **Parked** reachable from the first three and revivable (Parked → Idea or Exploring). Allowed moves: Idea → Exploring/Parked; Exploring → Pilot candidate/Parked/Idea; Pilot candidate → Adopted/Exploring/Parked; Parked → Idea/Exploring; Adopted is final (raise a new idea for follow-on work). Adoption requires impact and effort scores. Status is a planning label; adopting an idea is not approval for clinical use.
- Priority ranking (a simple heuristic, not a decision): `priority = impact ÷ effort × 10 + 0.5 × votes`. Unscored ideas rank after scored ones; Adopted and Parked ideas sort last.
- One vote per user per idea; voting again removes it.

## Research watchlist

Fields: title, source label, optional source URL (http/https only), summary, tags, relevance to Morut, evidence level, date added (America/Chicago), who added it, optional link to an idea. Evidence levels: `preclinical`, `peer-reviewed`, `vendor claim`, `news`, `internal note`, each with a plain-language caution shown on the page. Links open with `noopener noreferrer nofollow`.

Seeded entries are all labelled **EXAMPLE**:

- **CellGemma**: seen on LinkedIn (original link not captured). Recorded only from the post: open model from Google, Apache 2.0, built on Gemma 4 E4B, runs on a single GPU, predicts cell response to perturbations (drugs, cytokines, CRISPR) to help researchers prioritize drugs or CRISPR targets, and a reported finding in lab-grown cells that a CAR-T sensitization effect could be predicted. Evidence level `preclinical`: early findings only, not for clinical use, not independently verified by Morut.
- Three placeholder topics (AI-drafted department-head reports, privacy-preserving use of open models, non-camera fall-detection for residential homes) at evidence level `internal note`; no external claims are made.

Six EXAMPLE ideas are also seeded across divisions, including Adult Care Center. Replace or archive them as real ideas arrive; do not delete the database to reset the demo.

## Innovation brief generator

`GET /research/ideas/{id}/brief` fills a fixed template from the idea, its category and its linked watchlist items: **problem, proposed approach, data needed, risks, success metrics, next steps** (plus linked research). It makes no external AI or network calls. Privacy and clinical-safety risks are always included; preclinical, vendor-claim or news evidence adds a caution. Success metrics deliberately say "baseline to be measured" or "target set by the owner" rather than inventing numbers. The page prints cleanly and downloads as Markdown. Each generation is recorded in the audit log.

## Permissions

| Role | View | Contribute | Manage |
|---|:-:|:-:|:-:|
| admin, cfo, ops_manager | yes | yes | yes |
| analyst, requester, dept_head, finance_approver, security, acc_manager | yes | yes | no |

Keys `research.view`, `research.contribute`, `research.manage` are defined in `modules/permissions_ext.py`. Unknown roles have none.

## Intelligence assistant

Questions such as "Research and innovation summary", "research watchlist" or "idea board" return **aggregate** counts (ideas by status, watchlist size, top-priority idea titles) for roles with `research.view`, citing `modules/data/research.sqlite`. Clinical questions are still refused by the assistant's existing guard. The assistant page itself remains visible only to roles that already had access to it.

## Store and audit

`modules/data/research.sqlite`, created and seeded on first access (idempotent), contains `ideas`, `votes`, `comments`, `status_history`, `watch_items`, `metadata` and `events`. Every create, vote, comment, status change, score change and watchlist add:

1. commits with a row in `events` (append-only, hash-chained: sequence, previous hash, SHA-256) in the same SQLite transaction, and
2. writes an entry to the shared hash-chained audit log (`modules.audit`).

`verify_journal(user)` (managers) detects changed, removed or reordered journal rows; the board shows its result to managers. This detects tampering; it is not an externally anchored ledger. Free text is limited in length and rejects email addresses, phone-like numbers and resident/family/staff/record identifiers; output is HTML-escaped by Jinja.

## Verification

```sh
export PYTHONPATH=$PWD
ui/.venv/bin/python -m pytest -q                       # full suite
ui/.venv/bin/python -m pytest modules/tests/test_research.py -q
bash ui/run.sh  # 127.0.0.1:8501 by default
```

`ui/.venv` is a rebuildable cache: `ui/run.sh` recreates it from `ui/requirements.txt` (add `pytest` for tests).

## Follow-ups

Edit/delete of ideas and comments, notifications, attachments, duplicate detection, a research review cadence and an agreed decision rubric for Pilot candidate → Adopted. Real entries need a named reviewer for any item that touches clinical practice. No HOD email delivery or external messaging is part of this module.
