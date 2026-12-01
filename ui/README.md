# Morut Ops Console (web UI)

Modern **FastAPI + Jinja2/HTMX + Plotly** console for Morut (synthetic / de-identified ops & finance). Hospital-blue themed cards, Plotly charts, role-based navigation.

## Run

```bash
cd /workspace/hospital-ops/ui
./run.sh                 # http://127.0.0.1:8501
PORT=8000 ./run.sh
```

Env:
- `MORUT_UI_SECRET (alias RGH_UI_SECRET)` — session signing key (generated if unset; set for stable cookies)
- `PORT` / `HOST` — bind address (default `0.0.0.0:8501`)

Demo passwords live in `../.secrets/demo_passwords.txt` (chmod 600; never commit / never print).

## Pages

| Page | Permission gate |
|------|-----------------|
| Login | `scripts/access_control.authenticate` |
| Overview | `ops.summary.read` |
| Ops & Beds | `beds.read`; Approve/Override needs `beds.approve_high_risk` (ops_manager) — **logged only, never auto-commits** |
| Staffing | `staffing.read` |
| Finance | `finance.read` |
| Market Intel | market area perms (filtered) |
| Forecasts | ops/finance; auto “coming soon” until `predictive/output/*.csv` |
| Assistant | calls `assistant/ask.py "…" --user <u>`; “coming soon” until file exists |
| Briefs | latest ops + CFO briefs |
| Command Center | `capacity.read` (+ simulate) |
| Discharge | `discharge.read` |
| Denials | `denials.read` / `price_transparency.read` |
| Workforce | `workforce.read` (+ flags ops_manager) |
| Audit | `audit.read` / `audit.verify` (admin) |
| Interop | `interop.export` |
| Sustainability | `sustainability.read` |
| ED & Regulatory | `quality.read` |
| **Reports** | full library: morning briefs, CFO briefs, `charts/`, finance charts, market digests, forecast MD/CSV — searchable by date/type, preview + download, role-filtered (replaces Power BI as primary reporting surface; `powerbi/` untouched) |
| Admin | `users.manage` only (no data views) |

Banner on every page: synthetic data · decision support only · no clinical diagnosis.

## Layout

```
ui/
  run.sh  requirements.txt  README.md
  app/          # FastAPI (main, data, approvals, paths)
  templates/    # Jinja pages
  static/       # css/js
  data/         # approvals_log.jsonl, allocation_decisions.json (UI-local)
  screenshots/  # playwright captures
```

Does **not** edit `scripts/config.py`, brief scripts, `allocations.csv`, or other workers’ files.
