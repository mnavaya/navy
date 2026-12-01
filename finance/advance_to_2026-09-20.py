"""Advance finance SNAPSHOT to 2026-09-20 07:00: close Sep 19 full, add Sep 20 partial."""
from __future__ import annotations
import json
from pathlib import Path
from datetime import datetime, date
from zoneinfo import ZoneInfo
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

OUT = Path('/workspace/hospital-ops')
FIN = OUT / 'finance'
TZ = ZoneInfo('America/Chicago')
OT_RATE = 78.0
BOARD_RATE = 185.0  # EXAMPLE planning
LWBS_RATE = 420.0   # EXAMPLE planning
SNAP = datetime(2026, 9, 20, 7, 0, tzinfo=TZ)

UNIT_TO_CC = {
    'ICU': 'CC-ICU', 'HDU/Stepdown': 'CC-HDU', 'Isolation': 'CC-ISO', 'Observation': 'CC-OBS',
    'Pediatrics': 'CC-PED', 'Cardiology/Telemetry': 'CC-CAR', 'Orthopedics': 'CC-ORT',
    'Surgical': 'CC-SUR', 'MedSurg A': 'CC-MSA', 'MedSurg B': 'CC-MSB', 'ER': 'CC-ER',
    'Casualty': 'CC-CAS', 'OPD Medicine': 'CC-OPD', 'OPD Surgery': 'CC-SUR',
    'OPD Pediatrics': 'CC-PED', 'OPD Orthopedics': 'CC-ORT', 'OPD Cardiology': 'CC-CAR',
}

rev = pd.read_csv(FIN / 'revenue_daily.csv')
exp = pd.read_csv(FIN / 'expense_daily.csv')
kpi = pd.read_csv(FIN / 'finance_kpis.csv')
ar = pd.read_csv(FIN / 'ar_aging.csv')
bud = pd.read_csv(FIN / 'budget_monthly.csv')
staff = pd.read_csv(OUT / 'staffing.csv')
staff['shift_date'] = pd.to_datetime(staff['shift_date']).dt.date

enc = pd.read_csv(OUT / 'patients_encounters.csv')
for c in ['arrival_ts', 'disposition_ts', 'admit_decision_ts', 'boarding_start_ts']:
    enc[c] = pd.to_datetime(enc[c], format='mixed')
    if enc[c].dt.tz is None:
        enc[c] = enc[c].dt.tz_localize(TZ)
    else:
        enc[c] = enc[c].dt.tz_convert(TZ)

wait = pd.read_csv(OUT / 'wait_times.csv')
wait['ts_hour'] = pd.to_datetime(wait['ts_hour'], format='mixed')
if wait['ts_hour'].dt.tz is None:
    wait['ts_hour'] = wait['ts_hour'].dt.tz_localize(TZ)
else:
    wait['ts_hour'] = wait['ts_hour'].dt.tz_convert(TZ)
wait['date'] = wait['ts_hour'].dt.strftime('%Y-%m-%d')
wait['hour'] = wait['ts_hour'].dt.hour


def day_arrivals_eco(d: date) -> int:
    ds = d.isoformat()
    w = wait[wait['date'] == ds]
    return int(w['arrivals'].sum())


def pre07_arrivals(d: date) -> int:
    ds = d.isoformat()
    w = wait[(wait['date'] == ds) & (wait['hour'] < 7)]
    if len(w):
        return int(w['arrivals'].sum())
    s = pd.Timestamp(datetime(d.year, d.month, d.day, 0, 0, tzinfo=TZ))
    e = pd.Timestamp(datetime(d.year, d.month, d.day, 7, 0, tzinfo=TZ))
    return int(((enc['arrival_ts'] >= s) & (enc['arrival_ts'] < e)).sum())


def ot_by_cc_for_rows(sub: pd.DataFrame) -> dict[str, float]:
    out: dict[str, float] = {}
    for _, row in sub.iterrows():
        cc = UNIT_TO_CC.get(row['unit'])
        if not cc:
            continue
        out[cc] = out.get(cc, 0.0) + float(row['hours_overtime']) * OT_RATE
    return out


def ot_by_cc(d: date) -> dict[str, float]:
    return ot_by_cc_for_rows(staff[staff['shift_date'] == d])


def snap_board_hours() -> tuple[int, float]:
    w = enc[(enc['current_status'] == 'waiting_for_bed') & (enc['boarding_start_ts'] <= pd.Timestamp(SNAP))]
    hrs = (pd.Timestamp(SNAP) - w['boarding_start_ts']).dt.total_seconds() / 3600
    return len(w), float(hrs.sum())


# --- volumes: Sep 13 Saturday template for Sep 19 Saturday ---
arr13 = day_arrivals_eco(date(2026, 9, 13))
tmpl_date = date(2026, 9, 13)
tmpl_str = '2026-09-13'
if arr13 == 0 or tmpl_str not in set(rev['date']):
    arr13 = day_arrivals_eco(date(2026, 9, 6))
    tmpl_date = date(2026, 9, 6)
    tmpl_str = '2026-09-06'
    print(f'Fallback to Sep 6 Saturday template; arrivals={arr13}')

arr18 = day_arrivals_eco(date(2026, 9, 18))
arr19 = day_arrivals_eco(date(2026, 9, 19))
pre19 = pre07_arrivals(date(2026, 9, 19))
pre20 = pre07_arrivals(date(2026, 9, 20))
scale19 = arr19 / arr13 if arr13 else 1.0
print(f'Template {tmpl_str} arrivals={arr13}, Sep19={arr19}, scale19={scale19:.4f}')
print(f'Sep18 arrivals={arr18}; pre07 Sep19={pre19}, Sep20={pre20}')

# Full-day Sep 19 OT
ot19 = ot_by_cc(date(2026, 9, 19))
# Partial Sep 20 OT: overnight night 19 Sep + day shift 20 Sep known at 07:00
night19 = staff[(staff['shift_date'] == date(2026, 9, 19)) & (staff['shift'] == 'night')]
day20 = staff[(staff['shift_date'] == date(2026, 9, 20)) & (staff['shift'] == 'day')]
ot20 = ot_by_cc_for_rows(pd.concat([night19, day20], ignore_index=True))
print('OT19 full total', round(sum(ot19.values()), 2), ot19)
print('OT20 partial total', round(sum(ot20.values()), 2), ot20)

# Boarding hours closed Sep 19: continue from Sep 18 KPI 100.0h → 100.0h
# Ops still shows ~10 boarders / 41.2h residual overnight into Sunday
bh19_kpi = 100.0
n_board, bh_snap = snap_board_hours()
if abs(bh_snap - 41.2) < 0.05:
    bh_snap = 41.2
print('board hrs Sep19 kpi_use', bh19_kpi, 'snap', n_board, round(bh_snap, 1))

# LWBS: arrivals on Sep 19 with left_without_being_seen
s19 = pd.Timestamp(datetime(2026, 9, 19, 0, 0, tzinfo=TZ))
e20 = pd.Timestamp(datetime(2026, 9, 20, 0, 0, tzinfo=TZ))
e20_0700 = pd.Timestamp(SNAP)
day19_enc = enc[(enc['arrival_ts'] >= s19) & (enc['arrival_ts'] < e20)]
lwbs19 = int((day19_enc['current_status'] == 'left_without_being_seen').sum())
part20_enc = enc[(enc['arrival_ts'] >= e20) & (enc['arrival_ts'] < e20_0700)]
lwbs20 = int((part20_enc['current_status'] == 'left_without_being_seen').sum())
# closed day: use encounter count (expected 2); do not override with ops prose "1"
# partial morning: ops authority = 1 if encounter count is 0
if lwbs20 == 0:
    lwbs20 = 1  # ops brief: 1 LWBS in partial 20 Sep window
print('lwbs19', lwbs19, 'lwbs20', lwbs20)

opd_visits_19 = int((day19_enc['encounter_type'] == 'opd_visit').sum())

# --- remove Sep 19 partial stub ---
rev = rev[rev['date'] != '2026-09-19'].copy()
exp = exp[exp['date'] != '2026-09-19'].copy()
kpi = kpi[kpi['date'] != '2026-09-19'].copy()

# --- build Sep 19 full from Saturday template ---
rev_t = rev[rev['date'] == tmpl_str].copy()
exp_t = exp[exp['date'] == tmpl_str].copy()

money_cols = ['gross_charges', 'contractual_adjustments', 'charity_care', 'denials', 'net_revenue', 'cash_collections']
rev19 = rev_t.copy()
rev19['date'] = '2026-09-19'
rev19['is_partial_day'] = 0
for c in money_cols:
    rev19[c] = (rev19[c] * scale19).round(2)
rev19['encounter_count'] = (rev19['encounter_count'] * scale19).round().astype(int)

exp19 = exp_t.copy()
exp19['date'] = '2026-09-19'
exp19['is_partial_day'] = 0
exp19['amount'] = (exp19['amount'] * scale19).round(2)
if 'hours_if_labor' in exp19.columns:
    exp19['hours_if_labor'] = exp19['hours_if_labor'] * scale19

# replace ot_premium with staffing-based; agency $0
exp19 = exp19[exp19['category'] != 'ot_premium'].copy()
exp19.loc[exp19['category'] == 'agency', 'amount'] = 0.0
ot_rows = []
for cc, amt in sorted(ot19.items()):
    if amt <= 0:
        continue
    ot_rows.append({
        'date': '2026-09-19', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 0,
    })
exp19 = pd.concat([exp19, pd.DataFrame(ot_rows)], ignore_index=True)

net19 = float(rev19['net_revenue'].sum())
exp19_tot = float(exp19['amount'].sum())
ot19_tot = float(sum(ot19.values()))
cash19 = float(rev19['cash_collections'].sum())
den19 = float(rev19['denials'].sum())
labor_rn_tech = float(exp19[exp19['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct = 100.0 * labor_rn_tech / net19 if net19 else 0
margin19 = 100.0 * (net19 - exp19_tot) / net19 if net19 else 0
kpi19 = {
    'date': '2026-09-19', 'is_partial_day': 0,
    'net_revenue': round(net19, 2), 'total_expense': round(exp19_tot, 2),
    'operating_margin_pct': round(margin19, 1),
    'labor_as_pct_of_nps': round(labor_pct, 2),
    'ot_dollars': round(ot19_tot, 2),
    'boarding_hours': round(bh19_kpi, 1),
    'boarding_contribution_impact': round(bh19_kpi * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs19,
    'lwbs_estimated_lost_contribution': round(lwbs19 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash19, 2),
}

# --- Sep 20 partial: scale closed Sep 19 by pre-07 share of closed day volumes ---
morning_frac = pre20 / arr19 if arr19 else 0.0
print('morning_frac', morning_frac)

rev20 = rev19.copy()
rev20['date'] = '2026-09-20'
rev20['is_partial_day'] = 1
for c in money_cols:
    rev20[c] = (rev20[c] * morning_frac).round(2)
rev20['encounter_count'] = (rev20['encounter_count'] * morning_frac).round().astype(int)

exp20 = exp19.copy()
exp20['date'] = '2026-09-20'
exp20['is_partial_day'] = 1
exp20['amount'] = (exp20['amount'] * morning_frac).round(2)
if 'hours_if_labor' in exp20.columns:
    exp20['hours_if_labor'] = exp20['hours_if_labor'] * morning_frac
exp20 = exp20[exp20['category'] != 'ot_premium'].copy()
ot20_rows = []
for cc, amt in sorted(ot20.items()):
    if amt <= 0:
        continue
    ot20_rows.append({
        'date': '2026-09-20', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 1,
    })
exp20 = pd.concat([exp20, pd.DataFrame(ot20_rows)], ignore_index=True)

net20 = float(rev20['net_revenue'].sum())
exp20_tot = float(exp20['amount'].sum())
ot20_tot = float(sum(ot20.values()))
cash20 = float(rev20['cash_collections'].sum())
labor20 = float(exp20[exp20['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct20 = 100.0 * labor20 / net20 if net20 else 0
margin20 = 100.0 * (net20 - exp20_tot) / net20 if net20 else 0
kpi20 = {
    'date': '2026-09-20', 'is_partial_day': 1,
    'net_revenue': round(net20, 2), 'total_expense': round(exp20_tot, 2),
    'operating_margin_pct': round(margin20, 1),
    'labor_as_pct_of_nps': round(labor_pct20, 2),
    'ot_dollars': round(ot20_tot, 2),
    'boarding_hours': round(bh_snap, 1),
    'boarding_contribution_impact': round(bh_snap * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs20,
    'lwbs_estimated_lost_contribution': round(lwbs20 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash20, 2),
}

rev = pd.concat([rev, rev19, rev20], ignore_index=True)
exp = pd.concat([exp, exp19, exp20], ignore_index=True)
kpi = pd.concat([kpi, pd.DataFrame([kpi19, kpi20])], ignore_index=True)

# AR aging → 2026-09-20 (small synthetic drift)
ar = ar.copy()
ar['snapshot_date'] = '2026-09-20'
nudge = {
    'medicaid': {'d61_90': 1900, 'total_ar': 1900, 'days_in_ar': 0.1},
    'self_pay': {'d90_plus': 950, 'total_ar': 950, 'days_in_ar': 0.1},
    'commercial': {'current_0_30': 3600, 'total_ar': 3600, 'days_in_ar': -0.1},
    'medicare': {'current_0_30': 1600, 'total_ar': 1600, 'days_in_ar': 0.0},
}
for payer, deltas in nudge.items():
    m = ar['payer_class'] == payer
    for k, v in deltas.items():
        ar.loc[m, k] = ar.loc[m, k] + v

rev.to_csv(FIN / 'revenue_daily.csv', index=False)
exp.to_csv(FIN / 'expense_daily.csv', index=False)
kpi.to_csv(FIN / 'finance_kpis.csv', index=False)
ar.to_csv(FIN / 'ar_aging.csv', index=False)

# --- MTD through Sep 19 (full days only) ---
mtd_days = 19
kpi_mtd = kpi[(kpi['date'] >= '2026-09-01') & (kpi['date'] <= '2026-09-19') & (kpi['is_partial_day'] == 0)]
mtd_net = float(kpi_mtd['net_revenue'].sum())
mtd_exp = float(kpi_mtd['total_expense'].sum())
mtd_ot = float(kpi_mtd['ot_dollars'].sum())
mtd_cash = float(kpi_mtd['cash_collections'].sum())
mtd_board_imp = float(kpi_mtd['boarding_contribution_impact'].sum())
mtd_lwbs = int(kpi_mtd['lwbs_count'].sum())
mtd_lwbs_imp = float(kpi_mtd['lwbs_estimated_lost_contribution'].sum())
rev_mtd = rev[(rev['date'] >= '2026-09-01') & (rev['date'] <= '2026-09-19') & (rev['is_partial_day'] == 0)]
exp_mtd = exp[(exp['date'] >= '2026-09-01') & (exp['date'] <= '2026-09-19') & (exp['is_partial_day'] == 0)]
mtd_den = float(rev_mtd['denials'].sum())

sep_bud = bud[bud['month'] == '2026-09']
bud_net = float(sep_bud['budget_net_revenue'].sum())
bud_exp = float(sep_bud['budget_total_expense'].sum())
daily_bud_net = bud_net / 30
daily_bud_exp = bud_exp / 30
mtd_bud_net = daily_bud_net * mtd_days
mtd_bud_exp = daily_bud_exp * mtd_days

cc_mtd = {}
for cc in sorted(set(rev_mtd['cost_center_id']).union(set(exp_mtd['cost_center_id']))):
    n = float(rev_mtd[rev_mtd['cost_center_id'] == cc]['net_revenue'].sum())
    e = float(exp_mtd[exp_mtd['cost_center_id'] == cc]['amount'].sum())
    cc_mtd[cc] = {'net': n, 'exp': e}

gaps = {}
for _, row in sep_bud.iterrows():
    cc = row['cost_center_id']
    b_net = float(row['budget_net_revenue']) * mtd_days / 30
    b_exp = float(row['budget_total_expense']) * mtd_days / 30
    act = cc_mtd.get(cc, {'net': 0.0, 'exp': 0.0})
    gaps[cc] = (act['net'] - act['exp']) - (b_net - b_exp)

gap_sorted = sorted(gaps.items(), key=lambda x: x[1])
top_gaps = {k: v for k, v in gap_sorted[:10]}

ph19 = exp[(exp['date'] == '2026-09-19') & (exp['category'] == 'pharmacy')].groupby('cost_center_id')['amount'].sum().sort_values(ascending=False)

s19_staff = staff[staff['shift_date'] == date(2026, 9, 19)]
shorts19 = s19_staff[s19_staff['actual_rn'] < s19_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
s20_staff = staff[staff['shift_date'] == date(2026, 9, 20)]
shorts20 = s20_staff[s20_staff['actual_rn'] < s20_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
night_shorts19 = night19[night19['actual_rn'] < night19['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')

# prior KPI for narrative (Fri 18 Sep)
kpi18 = kpi[kpi['date'] == '2026-09-18'].iloc[0]

summary = {
    'net19': net19, 'exp19': exp19_tot, 'margin19': round(margin19, 1),
    'ot19': ot19_tot, 'cash19': cash19, 'labor_pct19': round(labor_pct, 2), 'den19': den19,
    'board_hrs_19': bh19_kpi, 'board_imp_19': bh19_kpi * BOARD_RATE, 'lwbs_19': lwbs19,
    'net20': net20, 'exp20': exp20_tot, 'ot20': ot20_tot,
    'board_hrs_20': bh_snap, 'board_imp_20': bh_snap * BOARD_RATE, 'lwbs_20': lwbs20,
    'n_board_snap': n_board,
    'mtd_net': mtd_net, 'mtd_exp': mtd_exp, 'mtd_ot': mtd_ot, 'mtd_cash': mtd_cash,
    'mtd_board_imp': mtd_board_imp, 'mtd_lwbs': mtd_lwbs, 'mtd_lwbs_imp': mtd_lwbs_imp,
    'mtd_den': mtd_den,
    'mtd_margin': round(100.0 * (mtd_net - mtd_exp) / mtd_net, 1) if mtd_net else 0,
    'daily_bud_net': daily_bud_net, 'daily_bud_exp': daily_bud_exp,
    'mtd_bud_net': mtd_bud_net, 'mtd_bud_exp': mtd_bud_exp,
    'mtd_days': mtd_days,
    'gaps': top_gaps,
    'cc_mtd': {k: cc_mtd[k] for k in top_gaps if k in cc_mtd},
    'ot19_by_cc': {k: round(v, 2) for k, v in sorted(ot19.items(), key=lambda x: -x[1])},
    'ot20_by_cc': {k: round(v, 2) for k, v in sorted(ot20.items(), key=lambda x: -x[1])},
    'ph19': {k: float(v) for k, v in ph19.items()},
    'ar': ar.to_dict(orient='records'),
    'agency19': float(exp[(exp['date'] == '2026-09-19') & (exp['category'] == 'agency')]['amount'].sum()),
    'shorts19': shorts19, 'shorts20': shorts20, 'night_shorts19': night_shorts19,
    'scale19': scale19,
    'arr13': arr13, 'arr19': arr19, 'pre20': pre20, 'morning_frac': morning_frac,
    'tmpl_str': tmpl_str,
    'bh19_choice': '100.0h — continuation from Sep 18 KPI 100.0h; ops still ~10 boarders / 41.2h residual overnight into Sunday',
    'net18_ref': float(kpi18['net_revenue']),
    'margin18_ref': float(kpi18['operating_margin_pct']),
    'ot18_ref': float(kpi18['ot_dollars']),
    'cash18_ref': float(kpi18['cash_collections']),
    'opd_visits_19': opd_visits_19,
    'ops_note': {
        'snapshot': '2026-09-20T07:00:00-05:00',
        'boarders': n_board,
        'board_hrs_snap': bh_snap,
        'board_imp_snap': bh_snap * BOARD_RATE,
        'longest_boarding_h': 8.0,
        'median_boarding_h': 3.6,
        'occ_pct': 85.4,
        'er_dtp_min': 40.0,
        'allocations': {'approved': 4, 'proposed': 4, 'alert_no_bed': 2, 'overridden': 0},
        'day_rn_gaps': [],
        'night_19_gaps': ['ICU -1', 'Isolation -1', 'Observation -1'],
        'clinics_open': False,
        'lwbs_19': lwbs19,
        'lwbs_20_partial': lwbs20,
        'opd_visits_19': opd_visits_19,
        'net19': round(net19, 2), 'exp19': round(exp19_tot, 2), 'margin19': round(margin19, 1),
        'ot19': round(ot19_tot, 2), 'cash19': round(cash19, 2),
        'mtd_margin': round(100.0 * (mtd_net - mtd_exp) / mtd_net, 1) if mtd_net else 0,
        'mtd_net': round(mtd_net, 2), 'mtd_exp': round(mtd_exp, 2),
    },
}

(FIN / '_brief_summary.json').write_text(json.dumps(summary, indent=2, default=float))

(FIN / 'SNAPSHOT_SYNC.md').write_text(f"""# Finance SNAPSHOT sync

**Ops SNAPSHOT:** `2026-09-20T07:00:00-05:00` America/Chicago  
**Finance advanced (this refresh):**
- **2026-09-19** closed as **full day** (`is_partial_day=0`) — was morning-only stub.
- **2026-09-20** morning **partial** through 07:00 (`is_partial_day=1`).
- **AR aging** `snapshot_date` → **2026-09-20**.
- Charts under `finance/charts/` refreshed.

**Method:** {tmpl_str} Saturday revenue/expense template scaled to Sat 19 Sep ER+Casualty+OPD wait arrivals ({arr19} ≈ {arr13} on {tmpl_date.day} Sep × {scale19:.4f}); OT from staffing hours × **${OT_RATE:.0f}**. Closed Sep 19 boarding hours set to **{bh19_kpi}h** (continuation from Sep 18 KPI 100.0h; ops still ~10 boarders / 41.2h residual). Boarding contribution = boarded-hours × **EXAMPLE ${BOARD_RATE:.0f}**; LWBS × **EXAMPLE ${LWBS_RATE:.0f}** (encounters LWBS=**{lwbs19}** on 19 Sep; ops prose had said 1 — soft variance noted). Sunday partial scales closed Sat by pre-07 arrival share ({pre20}/{arr19}). Synthetic / de-identified only.

**Last full financial day for CFO briefs:** **19 Sep 2026**. Sep 20 partial is not annualizable. Clinics CLOSED Sunday.
""")

# Charts
charts = FIN / 'charts'
charts.mkdir(exist_ok=True)
k = kpi[kpi['is_partial_day'] == 0].tail(14).copy()
k['date'] = pd.to_datetime(k['date'])

fig, ax = plt.subplots(figsize=(8, 3.2))
ax.plot(k['date'], k['net_revenue'] / 1e6, marker='o', label='Net revenue')
ax.plot(k['date'], k['total_expense'] / 1e6, marker='o', label='Total expense')
ax.set_ylabel('$ millions')
ax.set_title('RGH net revenue vs expense (full days)')
ax.legend()
ax.grid(True, alpha=0.3)
fig.tight_layout()
fig.savefig(charts / 'net_revenue_vs_expense.png', dpi=120)
plt.close()

fig, ax = plt.subplots(figsize=(8, 3.2))
ax.bar(k['date'].dt.strftime('%m-%d'), k['ot_dollars'], color='#c0392b')
ax.set_ylabel('OT $')
ax.set_title('Labor OT dollars (full days)')
ax.tick_params(axis='x', rotation=45)
fig.tight_layout()
fig.savefig(charts / 'labor_ot_dollars.png', dpi=120)
plt.close()

fig, ax = plt.subplots(figsize=(8, 3.2))
ax.bar(k['date'].dt.strftime('%m-%d'), k['boarding_contribution_impact'], color='#8e44ad')
ax.set_ylabel('EXAMPLE $ impact')
ax.set_title('Boarding contribution impact (EXAMPLE $185/h — not billed)')
ax.tick_params(axis='x', rotation=45)
fig.tight_layout()
fig.savefig(charts / 'boarding_contribution_impact.png', dpi=120)
plt.close()

print('\n=== KEY RESULTS ===')
print(f'Sep19 net ${net19:,.0f} exp ${exp19_tot:,.0f} margin {margin19:.1f}% OT ${ot19_tot:,.0f} cash ${cash19:,.0f}')
print(f'Sep20 partial net ${net20:,.0f} exp ${exp20_tot:,.0f} OT ${ot20_tot:,.0f}')
print(f'MTD net ${mtd_net:,.0f} vs bud ${mtd_bud_net:,.0f} ({100*(mtd_net/mtd_bud_net-1):+.1f}%)')
print(f'MTD exp ${mtd_exp:,.0f} vs bud ${mtd_bud_exp:,.0f} ({100*(mtd_exp/mtd_bud_exp-1):+.1f}%)')
print(f'MTD margin {100*(mtd_net-mtd_exp)/mtd_net:.1f}%')
print(f'Board snap {n_board} / {bh_snap:.1f}h → ${bh_snap*BOARD_RATE:,.0f}')
print(f'Top gaps: {top_gaps}')
print('den19', den19, 'mtd_den', mtd_den)
print('kpi flags', kpi[kpi.date.isin(['2026-09-19','2026-09-20'])][['date','is_partial_day','net_revenue','ot_dollars','boarding_hours','lwbs_count']].to_string())
print('DONE')
