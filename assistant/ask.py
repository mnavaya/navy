#!/usr/bin/env python3
"""Morut intelligence assistant (SYNTHETIC data). Deterministic intent routing -> pandas queries. No LLM / API keys.

  python3 assistant/ask.py "what is the ER arrivals forecast for tomorrow?" --user ops_demo
  python3 assistant/ask.py "..." --user cfo_demo --login      # password auth (prompt or MORUT_PASSWORD env)
  python3 assistant/ask.py --list-intents

Rules: every answer cites source file(s) and the computed numbers; says "not available" rather than guessing;
refuses clinical diagnosis/treatment and individual-patient questions; enforces role permissions via
scripts/access_control.py (PERMISSIONS / can / can_read_market_area).
Identity: without --login the role is looked up from users.json (same trust level as `scripts/users.py check`);
use --login for password-verified sessions.
"""
from __future__ import annotations
import argparse, getpass, json, os, re, sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
try:
    from scripts.access_control import authenticate, can, can_read_market_area, load_users
    ACL = "scripts/access_control.py"
except ImportError:  # TODO: fallback stub only if the access-control helper is missing
    ACL = "STUB (TODO: replace with scripts/access_control.py)"
    _P = {"finance.read": {"cfo", "analyst"}, "ops.summary.read": {"cfo", "ops_manager", "analyst"}, "ops.detail.read": {"ops_manager", "analyst"},
          "beds.read": {"ops_manager", "analyst"}, "staffing.read": {"ops_manager", "analyst"}, "market_intel.read.all": {"cfo", "analyst"},
          "users.manage": {"admin"}}
    def load_users(): p = ROOT / "users.json"; return json.loads(p.read_text()) if p.exists() else {}
    def authenticate(u, pw): return None
    def can(user, perm): return bool(user) and user["role"] in _P.get(perm, set())
    def can_read_market_area(user, area): return can(user, "market_intel.read.all")

OUT = ROOT / "predictive" / "output"
FC_LABEL = "SYNTHETIC-DATA FORECAST — operational decision support only"
NA = "not available"


class Ans:
    def __init__(self, text, sources, numbers=None, perm=None):
        self.text, self.sources, self.numbers, self.perm = text, sources, numbers or {}, perm


def rel(p): return str(Path(p).relative_to(ROOT))
def csv(p): return pd.read_csv(ROOT / p)
def money(x): return f"${x:,.0f}"


def _asof():
    asof = os.environ.get("MORUT_ASOF") or os.environ.get("RGH_ASOF")
    if asof: return pd.Timestamp(asof)
    return pd.Timestamp.now(tz="America/Chicago").tz_localize(None).normalize()


def last_full_day(df, col="date", partial="is_partial_day"):
    d = df[df[partial] == 0] if partial in df else df
    return d[col].max()


# ---------------- refusal ----------------
CLINICAL = re.compile(r"\b(diagnos\w*|treat(ment|ing)?|prescrib\w*|dos(e|age|ing)|prognos\w*|symptom\w*|should (he|she|they|the patient) (take|get|receive)|"
                      r"what('?s| is) wrong with|triage (this|my)|medical advice|antibiotic for|which drug|sepsis risk for)\b", re.I)
PATIENT = re.compile(r"\b(ENC-[0-9A-F]{4,}|PAT-[0-9A-F]{4,}|this patient|that patient|patient named|mr\.|mrs\.|ms\.)\b", re.I)


# ---------------- handlers ----------------
def _which_sources(q):
    out = []
    for k, v in [("casualty", "casualty"), ("opd", "opd"), ("outpatient", "opd"), ("clinic", "opd"), ("er", "er"), ("emergency", "er"), ("ed", "er")]:
        if re.search(rf"\b{k}\b", q, re.I) and v not in out: out.append(v)
    return out


def _target_date(q, dates):
    q = q.lower(); a = _asof()
    m = re.search(r"(20\d\d-\d\d-\d\d)", q)
    if m: return pd.Timestamp(m.group(1))
    if "tomorrow" in q: return a + pd.Timedelta(days=1)
    if "today" in q or "tonight" in q: return a
    for i, n in enumerate(["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]):
        if n in q: return a + pd.Timedelta(days=(i - a.dayofweek) % 7 or 7)
    return None


def h_arrivals(q):
    f = OUT / "arrivals_forecast.csv"
    if not f.exists(): return Ans(f"Arrivals forecast {NA} (run predictive/forecast.py).", [rel(f)])
    df = pd.read_csv(f, parse_dates=["date"]); srcs = _which_sources(q) or ["er", "casualty", "opd"]
    d = _target_date(q, df.date); week = re.search(r"week|7.?day|next \d+ days|14", q, re.I)
    lines, nums = [], {}
    for s in srcs:
        g = df[df.series == f"arrivals_{s}"]
        if d is not None and not week:
            r = g[g.date == d]
            if r.empty: lines.append(f"{s.upper()}: forecast for {d.date()} {NA} (horizon {g.date.min().date()}..{g.date.max().date()})."); continue
            r = r.iloc[0]
            lines.append(f"{s.upper()} {d.date()}: {r.forecast:.1f} arrivals (80% PI {r.pi80_low:.1f}–{r.pi80_high:.1f}); backtest MAE {r.backtest_mae}, MAPE {r.backtest_mape_pct}%.")
            nums[f"{s}_{d.date()}"] = r.forecast
        else:
            n = 7 if not re.search(r"14", q) else 14; g = g.head(n)
            lines.append(f"{s.upper()} next {n} days ({g.date.min().date()}..{g.date.max().date()}): total {g.forecast.sum():.0f} "
                         f"(sum of daily P10–P90 {g.pi80_low.sum():.0f}–{g.pi80_high.sum():.0f}, not a joint interval); peak {g.forecast.max():.1f} on {g.loc[g.forecast.idxmax(), 'date'].date()}; "
                         f"backtest MAPE {g.backtest_mape_pct.iloc[0]}%.")
            nums[f"{s}_total_{n}d"] = round(g.forecast.sum(), 1)
        ex = g.excluded_rebuild_days.dropna()
        if len(ex): lines.append(f"  note: {s.upper()} training excluded suspected history-rebuild days {ex.iloc[0]}.")
    return Ans("\n".join(lines) + f"\n[{FC_LABEL}]", [rel(f)], nums)


def h_er_overnight(q):
    f = OUT / "er_overnight_forecast.csv"
    if not f.exists(): return Ans(f"ER overnight forecast {NA}.", [rel(f)])
    df = pd.read_csv(f); w = df.loc[df.door_to_provider_min_forecast.idxmax()]; l = df.loc[df.lwbs_prob_ge1.idxmax()]
    txt = (f"Overnight ER (22:00–06:00) door-to-provider forecast ranges {df.door_to_provider_min_forecast.min()}–{df.door_to_provider_min_forecast.max()} min; "
           f"longest at {int(w.hour):02d}:00 ({w.door_to_provider_min_forecast} min, 80% PI {w.pi80_low}–{w.pi80_high}, backtest MAE {w.backtest_mae_min} min). "
           f"Highest LWBS risk hour {int(l.hour):02d}:00: P(≥1 LWBS)={l.lwbs_prob_ge1} (backtest Brier {l.lwbs_backtest_brier}); "
           f"expected overnight LWBS total {df.lwbs_expected_count.sum():.2f}.\n[{FC_LABEL}]")
    return Ans(txt, [rel(f)], {"max_d2p_min": w.door_to_provider_min_forecast, "max_lwbs_prob": l.lwbs_prob_ge1})


DEPTS = ["Cardiology", "Critical Care", "Emergency", "Isolation", "Medicine", "Orthopedics", "Pediatrics", "Surgery"]
DEPT_ALIASES = {"icu": "Critical Care", "critical": "Critical Care", "medsurg": "Medicine", "med surg": "Medicine", "medicine": "Medicine",
                "cardio": "Cardiology", "ortho": "Orthopedics", "peds": "Pediatrics", "pediatric": "Pediatrics", "surg": "Surgery",
                "isolation": "Isolation", "emergency": "Emergency"}


def _dept(q):
    for k, v in DEPT_ALIASES.items():
        if k in q.lower(): return v
    return None


def h_beds_forecast(q):
    f = OUT / "bed_census_forecast.csv"
    if not f.exists(): return Ans(f"Bed forecast {NA}.", [rel(f)])
    df = pd.read_csv(f); d = _dept(q); h = 72 if "72" in q else 48 if "48" in q else 24
    if re.search(r"board", q, re.I):
        t = df[(df.series == "census_total")]
        lines = [f"+{int(r.horizon_h)}h: projected boarder demand {r.boarder_demand_forecast:.1f} beds (P90 {r.boarder_demand_pi80_high:.1f}); projected census {r.forecast:.1f}/{int(r.staffed_beds)} staffed beds" for _, r in t.iterrows()]
        return Ans("Boarder demand (census above staffed beds):\n" + "\n".join(lines) +
                   f"\nCaveat: bed board may be frozen; ER hourly boarding counts in wait_times.csv are distorted by the daily history rebuild.\n[{FC_LABEL}]", [rel(f)],
                   {"boarders_24h": float(t.boarder_demand_forecast.iloc[0])})
    g = df[(df.series == "census") & (df.horizon_h == h)]
    if d: g = g[g.department == d]
    lines = [f"{r.department}: {r.forecast} of {r.staffed_beds} beds ({r.occupancy_pct_forecast}%), 80% PI {r.pi80_low}–{r.pi80_high}, now {r.occupied_now} occupied; backtest MAE {r.backtest_mae}, MAPE {r.backtest_mape_pct}%" for _, r in g.iterrows()]
    return Ans(f"Projected midnight census at +{h}h:\n" + "\n".join(lines) + "\nBacktest uses 2026-08-27..09-08 only (later inpatient history truncated).\n[" + FC_LABEL + "]",
               [rel(f), "beds.csv"], {r.department: r.forecast for _, r in g.iterrows()})


def h_beds_now(q):
    b = csv("beds.csv"); occ = (b.status == "occupied").sum(); n = len(b)
    by = b.groupby("department").status.apply(lambda s: (s == "occupied").sum())
    last = b.last_status_change_ts.max()
    d = _dept(q)
    if d: return Ans(f"{d}: {by.get(d, 0)} of {(b.department == d).sum()} beds occupied (bed board latest change {last}; board may be frozen).", ["beds.csv"], {d: int(by.get(d, 0))})
    return Ans(f"Bed board: {occ} of {n} beds occupied ({occ / n * 100:.1f}%); available {(b.status == 'available').sum()}, cleaning {(b.status == 'cleaning').sum()}, "
               f"reserved {(b.status == 'reserved').sum()}, blocked {(b.status == 'blocked_maintenance').sum()}. Latest status change {last} (caveat: board can be frozen for days).",
               ["beds.csv"], {"occupied": int(occ), "beds": n})


def h_staffing_risk(q):
    f = OUT / "staffing_shortfall_risk.csv"
    if not f.exists(): return Ans(f"Staffing risk {NA}.", [rel(f)])
    df = pd.read_csv(f)
    for sh in ("night", "evening", "day"):
        if sh in q.lower(): df = df[df["shift"] == sh]
    top = df.head(5)
    lines = [f"{r.unit} {r['shift']}: P(short)={r.shortfall_prob_per_shift}, expected {r.next7_expected_short_shifts} short shifts next 7d (80% PI {int(r.pi80_low)}–{int(r.pi80_high)}), band {r.risk_band}" for _, r in top.iterrows()]
    return Ans("Highest staffing-shortfall risk (short = actual RN or tech < budgeted):\n" + "\n".join(lines) +
               f"\nBacktest: Brier {df.backtest_brier.iloc[0]}, MAE {df.backtest_mae_short_shifts_14d.iloc[0]} short shifts per unit-shift over 14 days.\n[{FC_LABEL}]", [rel(f)],
               {f"{r.unit}|{r['shift']}": r.shortfall_prob_per_shift for _, r in top.iterrows()})


def h_overtime(q):
    s = csv("staffing.csv"); d = s.shift_date[s.shift_date < str(_asof().date())].max(); x = s[s.shift_date == d]
    top = x.groupby("unit").hours_overtime.sum().sort_values(ascending=False).head(3)
    return Ans(f"Overtime hours on {d} (latest full day): {x.hours_overtime.sum():.1f} h total; top units " + ", ".join(f"{u} {v:.1f} h" for u, v in top.items()) +
               f"; sick calls {int(x.sick_calls.sum())}.", ["staffing.csv"], {"ot_hours": round(x.hours_overtime.sum(), 1)})


def h_fin_projection(q):
    f = OUT / "finance_month_end_projection.csv"
    if not f.exists(): return Ans(f"Month-end projection {NA}.", [rel(f)])
    df = pd.read_csv(f).set_index("metric"); lines = []
    for m in df.index:
        r = df.loc[m]
        lines.append(f"{m}: MTD {money(r.mtd_actual)} ({r.mtd_full_days} full days) → month-end {money(r.month_end_projection)} (80% PI {money(r.pi80_low)}–{money(r.pi80_high)}); "
                     f"model {r.model}; month-end backtest MAPE {r.backtest_mape_pct}% on {r.backtest_months}")
    nr, te = df.loc["net_revenue", "month_end_projection"], df.loc["total_expense", "month_end_projection"]
    lines.append(f"Implied operating margin {(nr - te) / nr * 100:.1f}%. Budget comparison: {NA} (no {df.month.iloc[0]} budget).")
    return Ans("\n".join(lines) + f"\n[{FC_LABEL}]", [rel(f)], {"net_revenue_proj": nr, "expense_proj": te})


def h_fin_yesterday(q):
    k = csv("finance/finance_kpis.csv"); d = last_full_day(k); r = k[k.date == d].iloc[0]
    return Ans(f"{d} (latest full day): net revenue {money(r.net_revenue)}, total expense {money(r.total_expense)}, operating margin {r.operating_margin_pct}%, "
               f"OT {money(r.ot_dollars)}, cash collections {money(r.cash_collections)}, labor {r.labor_as_pct_of_nps}% of NPS.",
               ["finance/finance_kpis.csv"], {"net_revenue": r.net_revenue, "margin_pct": r.operating_margin_pct})


def h_ar(q):
    a = csv("finance/ar_aging.csv"); d = a.snapshot_date.max(); x = a[a.snapshot_date == d]
    lines = [f"{r.payer_class}: total AR {money(r.total_ar)}, 90+ {money(r.d90_plus)}, days in AR {r.days_in_ar}" for _, r in x.iterrows()]
    return Ans(f"AR aging snapshot {d}:\n" + "\n".join(lines), ["finance/ar_aging.csv"], {"total_ar": float(x.total_ar.sum())})


def h_budget(q):
    b = csv("finance/budget_monthly.csv"); m = re.search(r"(20\d\d-\d\d)", q)
    mon = m.group(1) if m else str(_asof().to_period("M"))
    x = b[b.month == mon]
    if x.empty: return Ans(f"Budget for {mon}: {NA} (budget_monthly.csv has months {', '.join(sorted(b.month.unique()))}).", ["finance/budget_monthly.csv"])
    return Ans(f"Budget {mon}: net revenue {money(x.budget_net_revenue.sum())}, total expense {money(x.budget_total_expense.sum())} across {len(x)} cost centers.",
               ["finance/budget_monthly.csv"], {"budget_net_revenue": x.budget_net_revenue.sum()})


def h_lwbs(q):
    w = csv("wait_times.csv"); w["d"] = w.ts_hour.str[:10]; d = w.d[w.d < str(_asof().date())].max(); x = w[w.d == d]
    by = x.groupby("area").lwbs.sum(); arr = x.groupby("area").arrivals.sum()
    t = by[by > 0]
    return Ans(f"LWBS on {d}: {int(by.sum())} total of {int(arr.sum())} arrivals ({by.sum() / arr.sum() * 100:.2f}%)" + (": " + ", ".join(f"{a} {int(v)}" for a, v in t.items()) if len(t) else "") + ".",
               ["wait_times.csv"], {"lwbs": int(by.sum())})


def h_allocations(q):
    a = csv("allocations.csv"); c = a.status.value_counts()
    pend = a[a.status.isin(["proposed", "pending", "pending_approval"])]
    hr = pend[pend.risk_flag == "high"]
    return Ans(f"Allocations: status counts {c.to_dict()}; pending {len(pend)} (high-risk pending {len(hr)}). Latest proposal {a.ts.max()}.",
               ["allocations.csv"], {"pending": len(pend), "high_risk_pending": len(hr)})


def h_meds(q):
    m = csv("medications.csv"); d = m.date[m.date < str(_asof().date())].max(); x = m[m.date == d]
    so = x[x.stockout_flags.notna() & (x.stockout_flags.astype(str).str.len() > 0)]
    return Ans(f"Pharmacy ops on {d} (latest full day, ward-level aggregates): stockout flags on {len(so)} wards" + (": " + "; ".join(f"{r.ward_id}={r.stockout_flags}" for _, r in so.iterrows()) if len(so) else "") +
               f"; controlled-substance variance count {int(x.controlled_substance_variance_count.sum())}; high-alert dispenses {int(x.high_alert_dispenses.sum())}.",
               ["medications.csv"], {"stockout_wards": len(so)})


AREAS = {"competitor": r"competit|merger|merge|rival|system", "payer": r"payer|reimburs|cms|opps|medicare rate|340b", "demand": r"demand|population|census bureau|aging",
         "supply": r"shortage|supply|drug pric", "regulatory": r"regulat|rule|policy"}


def h_market(q, user):
    f = ROOT / "market_intel" / "market_intel.csv"
    if not f.exists(): return Ans(f"Market intel digest {NA} (market_intel/ not present).", ["market_intel/market_intel.csv"])
    df = pd.read_csv(f); latest = df.date.max(); df = df[df.date == latest]
    areas = [a for a, rx in AREAS.items() if re.search(rx, q, re.I)] or sorted(df.area.unique())
    allowed = [a for a in areas if can_read_market_area(user, a)]; denied = [a for a in areas if a not in allowed]
    x = df[df.area.isin(allowed)]
    if x.empty:
        return Ans(f"Access denied for market areas {denied} for role {user['role']}." if denied else f"No market items for {areas} in digest {latest}: {NA}.", [rel(f)], perm="market_intel")
    x = x.assign(o=x.relevance.map({"high": 0, "medium": 1, "low": 2})).sort_values("o").head(6)
    lines = [f"[{r.relevance.upper()}] ({r.area}) {r.headline} — {r.source_name}, {r.published} <{r.source_url}>" for _, r in x.iterrows()]
    note = f"\n(withheld areas for your role: {denied})" if denied else ""
    return Ans(f"Market intel digest {latest} (PUBLIC data, separate from internal synthetic data):\n" + "\n".join(lines) + note, [rel(f)], {"items": len(x)})


def h_users(q, user):
    u = load_users()
    return Ans("Users: " + ", ".join(f"{n} ({v['role']}{', disabled' if v.get('disabled') else ''})" for n, v in sorted(u.items())), ["users.json (names/roles only)"], {"users": len(u)})


def h_summary(q):
    parts = [h_beds_now(q), h_lwbs(q)]
    return Ans("Ops summary:\n- " + "\n- ".join(p.text for p in parts), sum((p.sources for p in parts), []))


def h_adult_care(q, user):
    from modules import adult_care as acc
    from modules.permissions_ext import can as acc_can
    if not acc_can(user, 'acc.view'):
        return Ans("Access denied: acc.view is required.", ["modules/permissions_ext.py"], perm="acc.view")
    # Only aggregate data; never expose resident records or family/incident notes.
    for rx, perm in [(r"bill|balanc|fee|invoice|payment|arrear", "acc.billing"),
                     (r"family|visit|update", "acc.family"), (r"incident|fall|safety", "acc.incidents")]:
        if re.search(rx,q,re.I) and not acc_can(user,perm):
            return Ans(f"Access denied: {perm} is required.", ["modules/permissions_ext.py"], perm=perm)
    if re.search(r"ACC-\d+|CG-\d+|FAM-\d+|individual resident|resident named", q,re.I):
        return Ans("Only aggregate Adult Care Center metrics are available; no individual records or notes.", [], perm="acc.view")
    data=acc.snapshot(user)
    n=data['summary']
    text=(f"Morut Adult Care Center ({data['day']}, America/Chicago): {n['occupied']}/{n['beds']} beds occupied "
          f"({n['occupancy']}%); waitlist {n['waitlist']}; caregiver shift gaps {n['staffing_gaps']}; "
          f"open incidents {n['open_incidents']}; activities today {len(data['activities'])}.")
    if acc_can(user,'acc.billing'):
        text+=f" Outstanding USD {n['outstanding_cents']/100:,.2f}; overdue USD {n['arrears_cents']/100:,.2f}."
    text+=f" Synthetic operational data; seeded {data['seed_date']}. Staffing target is an example, not a clinical or legal standard."
    return Ans(text, ["modules/data/adult_care.sqlite"], n, perm="acc.view")


def h_research(q, user):
    from modules import research
    from modules.permissions_ext import can as r_can
    if not r_can(user, 'research.view'):
        return Ans("Access denied: research.view is required.", ["modules/permissions_ext.py"], perm="research.view")
    n = research.summary(user)
    st = ", ".join(f"{k} {v}" for k, v in n['by_status'].items())
    top = "; ".join(f"{t} (priority {p})" for _, t, p in n['top']) or "none scored yet"
    text = (f"Morut Research & Innovation: {n['ideas']} ideas ({st}); {n['watch_items']} watchlist items. "
            f"Top open priorities: {top}. Seeded EXAMPLE planning content, not verified findings or decisions. "
            "Research items are not clinical guidance.")
    return Ans(text, ["modules/data/research.sqlite"], {'ideas': n['ideas'], 'watch_items': n['watch_items']}, perm="research.view")


# (name, regex, permission, handler, needs_user)
INTENTS = [
    ("users", r"\b(users?|accounts?|who has access|roles?)\b", "users.manage", h_users, True),
    ("fin_projection", r"(month.?end|projection|project|forecast).*(revenue|expense|overtime|ot|margin|finance)|(revenue|expense|overtime|margin).*(month.?end|projection|forecast|end of (the )?month)", "finance.read", h_fin_projection, False),
    ("budget", r"budget", "finance.read", h_budget, False),
    ("ar", r"\b(ar|a/r|receivable|days in ar|aging)\b", "finance.read", h_ar, False),
    ("market", r"market|competit|merger|payer|reimburs|cms|340b|shortage|regulat|census bureau|population", "MARKET", h_market, True),
    ("fin_yesterday", r"(net revenue|revenue|expense|margin|cash collection)", "finance.read", h_fin_yesterday, False),
    ("staffing_risk", r"(staff|short|nurse|\brn\b|understaff).*(risk|forecast|next|short)|shortfall", "staffing.read", h_staffing_risk, False),
    ("er_overnight", r"(overnight|night|door.?to.?provider|d2p|lwbs risk|lwbs probab)", "ops.detail.read", h_er_overnight, False),
    ("arrivals", r"(arrival|volume|visits?|patients? (will|to) (come|arrive)|how busy)", "ops.detail.read", h_arrivals, False),
    ("boarders", r"board", "beds.read", h_beds_forecast, False),
    ("beds_forecast", r"(bed|census|occupan).*(forecast|next|24|48|72|tomorrow|project)|(forecast|project).*(bed|census|occupan)", "beds.read", h_beds_forecast, False),
    ("overtime", r"overtime|\bot hours|sick call", "staffing.read", h_overtime, False),
    ("allocations", r"allocat|approval|pending (bed|request)", "beds.read", h_allocations, False),
    ("meds", r"stockout|pharmacy|controlled substance|high.alert", "ops.detail.read", h_meds, False),
    ("lwbs", r"lwbs|left without", "ops.summary.read", h_lwbs, False),
    ("summary", r"summary|overview|how are we doing|status", "ops.summary.read", h_summary, False),
    ("beds_now", r"bed|occupan|census", "ops.summary.read", h_beds_now, False),
]


def answer(q: str, user: dict | None) -> Ans:
    if not user: return Ans("Access denied: unknown or disabled user.", [ACL])
    if CLINICAL.search(q):
        return Ans("I can't help with clinical diagnosis, treatment, dosing, or individual medical advice. This assistant provides operational decision support "
                   "on synthetic aggregate data only. Please consult the responsible clinician.", [], perm="refused_clinical")
    if PATIENT.search(q):
        return Ans("I don't answer questions about individual patients or encounters; only aggregate operational metrics are available.", [], perm="refused_patient_level")
    if re.search(r"adult care|care (center|home)|residential home|\bacc\b", q,re.I):
        result=h_adult_care(q,user); result.intent='adult_care'
        return result
    if re.search(r"research (&|and) innovation|research (tab|watchlist|ideas?|notes)|innovation|idea board|watchlist|brainstorm", q, re.I):
        result = h_research(q, user); result.intent = 'research'
        return result
    for name, rx, perm, fn, needs_user in INTENTS:
        if re.search(rx, q, re.I):
            if perm != "MARKET" and not can(user, perm):
                return Ans(f"Access denied: role '{user['role']}' lacks permission '{perm}' required for '{name}' questions.", [ACL], perm=perm)
            try:
                a = fn(q, user) if needs_user else fn(q)
            except FileNotFoundError as e:
                a = Ans(f"Data {NA}: {e.filename}", [])
            a.perm = a.perm or perm; a.intent = name
            return a
    return Ans(f"I can't answer that from the available data: {NA}. Supported topics: " + ", ".join(i[0] for i in INTENTS) + ".", [])


def resolve_user(username, login):
    if login:
        pw = (os.environ.get("MORUT_PASSWORD") or os.environ.get("RGH_PASSWORD")) or getpass.getpass(f"password for {username}: ")
        return authenticate(username, pw)
    u = load_users().get(username)
    return {"username": username, "role": u["role"]} if u and not u.get("disabled") else None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("question", nargs="?"); ap.add_argument("--user", required=False)
    ap.add_argument("--login", action="store_true", help="verify password (MORUT_PASSWORD env or prompt)")
    ap.add_argument("--json", action="store_true"); ap.add_argument("--list-intents", action="store_true")
    a = ap.parse_args()
    if a.list_intents:
        for n, rx, p, *_ in INTENTS: print(f"{n:15} perm={p:18} pattern={rx}")
        return
    if not a.question or not a.user: ap.error("question and --user are required")
    user = resolve_user(a.user, a.login); ans = answer(a.question, user)
    if a.json:
        print(json.dumps(dict(question=a.question, user=a.user, role=(user or {}).get("role"), intent=getattr(ans, "intent", None), permission=ans.perm,
                              answer=ans.text, sources=ans.sources, numbers={k: float(v) for k, v in ans.numbers.items()}), indent=2)); return
    print(ans.text)
    print(f"Sources: {', '.join(ans.sources) if ans.sources else 'none'}")
    if ans.numbers: print("Computed: " + "; ".join(f"{k}={float(v):,.2f}" for k, v in ans.numbers.items()))
    print(f"(user={a.user} role={(user or {}).get('role')} acl={ACL}{'' if a.login else '; role lookup, not password-verified'})")


if __name__ == "__main__":
    main()
