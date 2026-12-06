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

- **CellGemma**: seen on LinkedIn (original link not captured; source URL left blank). Recorded only from the post: open model from Google, Apache 2.0, built on Gemma 4 E4B, runs on a single GPU, predicts cell response to perturbations (drugs, cytokines, CRISPR) to help researchers prioritize drugs or CRISPR targets, and a reported finding in lab-grown cells that a CAR-T sensitization effect could be predicted. Evidence level `preclinical`: early findings only, not for clinical use, not independently verified by Morut.
- **MedGemma 2**: recorded only from James Manyika's LinkedIn post (`https://lnkd.in/p/gAUNq5ex`). Google's open model trained on clinical knowledge, released in the same week as CellGemma. Foundational research published in Nature Medicine ("An open vision-language model for diverse medical applications"). Use cases described in the post: apps that help clinicians access the right patient information or history at the right time, verify responses against medical literature or a health system's own guidelines, and evaluate clinical scores with established guidelines. The post states that MedGemma (since 2025) has been downloaded more than 10 million times and that more than 1,000 specialized models have been built on it; those usage figures are company claims. Evidence level `vendor claim` (the paper is peer-reviewed; the usage statistics are a vendor claim). Clinical use requires local validation and clinician sign-off; this entry is not approval for any clinical use. Linked to the guideline-checked decision-support idea below.
- Three placeholder topics (AI-drafted department-head reports, privacy-preserving use of open models, non-camera fall-detection for residential homes) at evidence level `internal note`; no external claims are made.

Seven EXAMPLE ideas are also seeded across divisions, including Adult Care Center and a hospital-wide (Cross-division) idea, **Guideline-checked clinical decision support with staff sign-off**: an open model (for example MedGemma 2) evaluated offline to surface protocol or guideline excerpts and score calculations for staff review; it never diagnoses; every suggestion is logged with the model version, the sources used and the approving clinician; pilot only after local validation. Replace or archive seeded rows as real ideas arrive; do not delete the database to reset the demo. `init_db()` backfills these catalog rows into databases that were seeded before they existed.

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

`modules/data/research.sqlite`, created and seeded on first access (idempotent), contains `ideas`, `votes`, `comments`, `status_history`, `watch_items`, `metadata` and `events`. Every create, vote, comment, status change, score change and watchlist add (including CLI adds):

1. commits with a row in `events` (append-only, hash-chained: sequence, previous hash, SHA-256) in the same SQLite transaction, and
2. writes an entry to the shared hash-chained audit log (`modules.audit`).

`verify_journal(user)` (managers) detects changed, removed or reordered journal rows; the board shows its result to managers. This detects tampering; it is not an externally anchored ledger. Free text is limited in length and rejects email addresses, phone-like numbers and resident/family/staff/record identifiers; output is HTML-escaped by Jinja.

## Watchlist CLI

Use this to add items spotted on the web (news, papers, vendor posts) without opening the UI. It creates and seeds the database if needed, validates with the same rules as the form, and skips a row whose normalized URL or title is already present (empty URLs are not treated as duplicates of each other). The actor on the hash-chained journal and the shared audit log is `research-bot`. Output is JSON.

```sh
export PYTHONPATH=$PWD
# add (optional --seen-via, --idea-id, --example)
ui/.venv/bin/python scripts/research_add.py add \
  --title "MedGemma 2: open model trained on clinical knowledge (EXAMPLE entry)" \
  --source-url "https://lnkd.in/p/gAUNq5ex" \
  --summary "..." --tags "open-model, clinical-knowledge, decision-support, google" \
  --relevance "..." --evidence "vendor claim" \
  --seen-via "LinkedIn post by James Manyika" --example

ui/.venv/bin/python scripts/research_add.py list --since 2026-12-01
ui/.venv/bin/python scripts/research_add.py exists --title "MedGemma 2: open model trained on clinical knowledge (EXAMPLE entry)"
ui/.venv/bin/python scripts/research_add.py exists --source-url "https://lnkd.in/p/gAUNq5ex"
```

`python -m modules.research add|list|exists ...` is equivalent. Exit code 0 means added, skipped (duplicate) or a successful query; 2 means a validation or usage error (also JSON).

## Verification

```sh
export PYTHONPATH=$PWD
ui/.venv/bin/python -m pytest -q                       # full suite
ui/.venv/bin/python -m pytest modules/tests/test_research.py -q
bash ui/run.sh  # 127.0.0.1:8501 by default
```

`ui/.venv` is a rebuildable cache: `ui/run.sh` recreates it from `ui/requirements.txt` (add `pytest` for tests).

## Follow-ups

Edit/delete of ideas and comments, notifications, attachments, UI-side duplicate detection, a scheduled web scan that feeds this CLI, a research review cadence and an agreed decision rubric for Pilot candidate → Adopted. Real entries need a named reviewer for any item that touches clinical practice. No HOD email delivery or external messaging is part of this module.
