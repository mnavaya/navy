"""Advance finance SNAPSHOT to 2026-09-21 07:00: close Sep 20 full, add Sep 21 partial."""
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
SNAP = datetime(2026, 9, 21, 7, 0, tzinfo=TZ)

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


# --- volumes: Sep 6 Sunday template for Sep 20 Sunday ---
arr06 = day_arrivals_eco(date(2026, 9, 6))
tmpl_date = date(2026, 9, 6)
tmpl_str = '2026-09-06'
if arr06 == 0 or tmpl_str not in set(rev['date']):
    arr06 = day_arrivals_eco(date(2026, 8, 30))
    tmpl_date = date(2026, 8, 30)
    tmpl_str = '2026-08-30'
    print(f'Fallback to Aug 30 Sunday template; arrivals={arr06}')

arr19 = day_arrivals_eco(date(2026, 9, 19))
arr20 = day_arrivals_eco(date(2026, 9, 20))
pre20 = pre07_arrivals(date(2026, 9, 20))
pre21 = pre07_arrivals(date(2026, 9, 21))
scale20 = arr20 / arr06 if arr06 else 1.0
print(f'Template {tmpl_str} arrivals={arr06}, Sep20={arr20}, scale20={scale20:.4f}')
print(f'Sep19 arrivals={arr19}; pre07 Sep20={pre20}, Sep21={pre21}')

# Full-day Sep 20 OT
ot20 = ot_by_cc(date(2026, 9, 20))
# Partial Sep 21 OT: overnight night 20 Sep + day shift 21 Sep known at 07:00
night20 = staff[(staff['shift_date'] == date(2026, 9, 20)) & (staff['shift'] == 'night')]
day21 = staff[(staff['shift_date'] == date(2026, 9, 21)) & (staff['shift'] == 'day')]
ot21 = ot_by_cc_for_rows(pd.concat([night20, day21], ignore_index=True))
print('OT20 full total', round(sum(ot20.values()), 2), ot20)
print('OT21 partial total', round(sum(ot21.values()), 2), ot21)

# Boarding hours closed Sep 20: continue 100.0h (residual still ~10 / 41.2h into Monday)
bh20_kpi = 100.0
n_board, bh_snap = snap_board_hours()
if abs(bh_snap - 41.2) < 0.05:
    bh_snap = 41.2
print('board hrs Sep20 kpi_use', bh20_kpi, 'snap', n_board, round(bh_snap, 1))

# LWBS
s20 = pd.Timestamp(datetime(2026, 9, 20, 0, 0, tzinfo=TZ))
e21 = pd.Timestamp(datetime(2026, 9, 21, 0, 0, tzinfo=TZ))
e21_0700 = pd.Timestamp(SNAP)
day20_enc = enc[(enc['arrival_ts'] >= s20) & (enc['arrival_ts'] < e21)]
lwbs20 = int((day20_enc['current_status'] == 'left_without_being_seen').sum())
part21_enc = enc[(enc['arrival_ts'] >= e21) & (enc['arrival_ts'] < e21_0700)]
lwbs21 = int((part21_enc['current_status'] == 'left_without_being_seen').sum())
print('lwbs20', lwbs20, 'lwbs21', lwbs21)

opd_visits_20 = int((day20_enc['encounter_type'] == 'opd_visit').sum())
opd_visits_21_part = int((part21_enc['encounter_type'] == 'opd_visit').sum())

# --- remove Sep 20 partial stub ---
rev = rev[rev['date'] != '2026-09-20'].copy()
exp = exp[exp['date'] != '2026-09-20'].copy()
kpi = kpi[kpi['date'] != '2026-09-20'].copy()

# --- build Sep 20 full from Sunday template ---
rev_t = rev[rev['date'] == tmpl_str].copy()
exp_t = exp[exp['date'] == tmpl_str].copy()

money_cols = ['gross_charges', 'contractual_adjustments', 'charity_care', 'denials', 'net_revenue', 'cash_collections']
rev20 = rev_t.copy()
rev20['date'] = '2026-09-20'
rev20['is_partial_day'] = 0
for c in money_cols:
    rev20[c] = (rev20[c] * scale20).round(2)
rev20['encounter_count'] = (rev20['encounter_count'] * scale20).round().astype(int)

exp20 = exp_t.copy()
exp20['date'] = '2026-09-20'
exp20['is_partial_day'] = 0
exp20['amount'] = (exp20['amount'] * scale20).round(2)
if 'hours_if_labor' in exp20.columns:
    exp20['hours_if_labor'] = exp20['hours_if_labor'] * scale20

# replace ot_premium with staffing-based; agency $0
exp20 = exp20[exp20['category'] != 'ot_premium'].copy()
exp20.loc[exp20['category'] == 'agency', 'amount'] = 0.0
ot_rows = []
for cc, amt in sorted(ot20.items()):
    if amt <= 0:
        continue
    ot_rows.append({
        'date': '2026-09-20', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 0,
    })
exp20 = pd.concat([exp20, pd.DataFrame(ot_rows)], ignore_index=True)

net20 = float(rev20['net_revenue'].sum())
exp20_tot = float(exp20['amount'].sum())
ot20_tot = float(sum(ot20.values()))
cash20 = float(rev20['cash_collections'].sum())
den20 = float(rev20['denials'].sum())
labor_rn_tech = float(exp20[exp20['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct = 100.0 * labor_rn_tech / net20 if net20 else 0
margin20 = 100.0 * (net20 - exp20_tot) / net20 if net20 else 0
kpi20 = {
    'date': '2026-09-20', 'is_partial_day': 0,
    'net_revenue': round(net20, 2), 'total_expense': round(exp20_tot, 2),
    'operating_margin_pct': round(margin20, 1),
    'labor_as_pct_of_nps': round(labor_pct, 2),
    'ot_dollars': round(ot20_tot, 2),
    'boarding_hours': round(bh20_kpi, 1),
    'boarding_contribution_impact': round(bh20_kpi * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs20,
    'lwbs_estimated_lost_contribution': round(lwbs20 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash20, 2),
}

# --- Sep 21 partial: scale closed Sep 20 by pre-07 share of closed day volumes ---
morning_frac = pre21 / arr20 if arr20 else 0.0
print('morning_frac', morning_frac)

rev21 = rev20.copy()
rev21['date'] = '2026-09-21'
rev21['is_partial_day'] = 1
for c in money_cols:
    rev21[c] = (rev21[c] * morning_frac).round(2)
rev21['encounter_count'] = (rev21['encounter_count'] * morning_frac).round().astype(int)

exp21 = exp20.copy()
exp21['date'] = '2026-09-21'
exp21['is_partial_day'] = 1
exp21['amount'] = (exp21['amount'] * morning_frac).round(2)
if 'hours_if_labor' in exp21.columns:
    exp21['hours_if_labor'] = exp21['hours_if_labor'] * morning_frac
exp21 = exp21[exp21['category'] != 'ot_premium'].copy()
ot21_rows = []
for cc, amt in sorted(ot21.items()):
    if amt <= 0:
        continue
    ot21_rows.append({
        'date': '2026-09-21', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 1,
    })
exp21 = pd.concat([exp21, pd.DataFrame(ot21_rows)], ignore_index=True)

net21 = float(rev21['net_revenue'].sum())
exp21_tot = float(exp21['amount'].sum())
ot21_tot = float(sum(ot21.values()))
cash21 = float(rev21['cash_collections'].sum())
labor21 = float(exp21[exp21['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct21 = 100.0 * labor21 / net21 if net21 else 0
margin21 = 100.0 * (net21 - exp21_tot) / net21 if net21 else 0
kpi21 = {
    'date': '2026-09-21', 'is_partial_day': 1,
    'net_revenue': round(net21, 2), 'total_expense': round(exp21_tot, 2),
    'operating_margin_pct': round(margin21, 1),
    'labor_as_pct_of_nps': round(labor_pct21, 2),
    'ot_dollars': round(ot21_tot, 2),
    'boarding_hours': round(bh_snap, 1),
    'boarding_contribution_impact': round(bh_snap * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs21,
    'lwbs_estimated_lost_contribution': round(lwbs21 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash21, 2),
}

rev = pd.concat([rev, rev20, rev21], ignore_index=True)
exp = pd.concat([exp, exp20, exp21], ignore_index=True)
kpi = pd.concat([kpi, pd.DataFrame([kpi20, kpi21])], ignore_index=True)

# AR aging → 2026-09-21 (small synthetic drift)
ar = ar.copy()
ar['snapshot_date'] = '2026-09-21'
nudge = {
    'medicaid': {'d61_90': 2100, 'total_ar': 2100, 'days_in_ar': 0.1},
    'self_pay': {'d90_plus': 1100, 'total_ar': 1100, 'days_in_ar': 0.1},
    'commercial': {'current_0_30': 4200, 'total_ar': 4200, 'days_in_ar': -0.1},
    'medicare': {'current_0_30': 1800, 'total_ar': 1800, 'days_in_ar': 0.0},
}
for payer, deltas in nudge.items():
    m = ar['payer_class'] == payer
    for k, v in deltas.items():
        ar.loc[m, k] = ar.loc[m, k] + v

rev.to_csv(FIN / 'revenue_daily.csv', index=False)
exp.to_csv(FIN / 'expense_daily.csv', index=False)
kpi.to_csv(FIN / 'finance_kpis.csv', index=False)
ar.to_csv(FIN / 'ar_aging.csv', index=False)

# --- MTD through Sep 20 (full days only) ---
mtd_days = 20
kpi_mtd = kpi[(kpi['date'] >= '2026-09-01') & (kpi['date'] <= '2026-09-20') & (kpi['is_partial_day'] == 0)]
mtd_net = float(kpi_mtd['net_revenue'].sum())
mtd_exp = float(kpi_mtd['total_expense'].sum())
mtd_ot = float(kpi_mtd['ot_dollars'].sum())
mtd_cash = float(kpi_mtd['cash_collections'].sum())
mtd_board_imp = float(kpi_mtd['boarding_contribution_impact'].sum())
mtd_lwbs = int(kpi_mtd['lwbs_count'].sum())
mtd_lwbs_imp = float(kpi_mtd['lwbs_estimated_lost_contribution'].sum())
rev_mtd = rev[(rev['date'] >= '2026-09-01') & (rev['date'] <= '2026-09-20') & (rev['is_partial_day'] == 0)]
exp_mtd = exp[(exp['date'] >= '2026-09-01') & (exp['date'] <= '2026-09-20') & (exp['is_partial_day'] == 0)]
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

ph20 = exp[(exp['date'] == '2026-09-20') & (exp['category'] == 'pharmacy')].groupby('cost_center_id')['amount'].sum().sort_values(ascending=False)

s20_staff = staff[staff['shift_date'] == date(2026, 9, 20)]
shorts20 = s20_staff[s20_staff['actual_rn'] < s20_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
s21_staff = staff[staff['shift_date'] == date(2026, 9, 21)]
shorts21 = s21_staff[s21_staff['actual_rn'] < s21_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
night_shorts20 = night20[night20['actual_rn'] < night20['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')

# prior KPI for narrative (Sat 19 Sep)
kpi19 = kpi[kpi['date'] == '2026-09-19'].iloc[0]

summary = {
    'net20': net20, 'exp20': exp20_tot, 'margin20': round(margin20, 1),
    'ot20': ot20_tot, 'cash20': cash20, 'labor_pct20': round(labor_pct, 2), 'den20': den20,
    'board_hrs_20': bh20_kpi, 'board_imp_20': bh20_kpi * BOARD_RATE, 'lwbs_20': lwbs20,
    'net21': net21, 'exp21': exp21_tot, 'ot21': ot21_tot,
    'board_hrs_21': bh_snap, 'board_imp_21': bh_snap * BOARD_RATE, 'lwbs_21': lwbs21,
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
    'ot20_by_cc': {k: round(v, 2) for k, v in sorted(ot20.items(), key=lambda x: -x[1])},
    'ot21_by_cc': {k: round(v, 2) for k, v in sorted(ot21.items(), key=lambda x: -x[1])},
    'ph20': {k: float(v) for k, v in ph20.items()},
    'ar': ar.to_dict(orient='records'),
    'agency20': float(exp[(exp['date'] == '2026-09-20') & (exp['category'] == 'agency')]['amount'].sum()),
    'shorts20': shorts20, 'shorts21': shorts21, 'night_shorts20': night_shorts20,
    'scale20': scale20,
    'arr06': arr06, 'arr20': arr20, 'pre21': pre21, 'morning_frac': morning_frac,
    'tmpl_str': tmpl_str,
    'bh20_choice': '100.0h — continuation from Sep 19 KPI 100.0h; ops still ~10 boarders / 41.2h residual overnight into Monday',
    'net19_ref': float(kpi19['net_revenue']),
    'margin19_ref': float(kpi19['operating_margin_pct']),
    'ot19_ref': float(kpi19['ot_dollars']),
    'cash19_ref': float(kpi19['cash_collections']),
    'opd_visits_20': opd_visits_20,
    'opd_visits_21_part': opd_visits_21_part,
    'ops_note': {
        'snapshot': '2026-09-21T07:00:00-05:00',
        'boarders': n_board,
        'board_hrs_snap': bh_snap,
        'board_imp_snap': bh_snap * BOARD_RATE,
        'longest_boarding_h': 8.0,
        'median_boarding_h': 3.6,
        'occ_pct': 85.4,
        'er_dtp_min': 40.0,
        'allocations': {'approved': 4, 'proposed': 4, 'alert_no_bed': 2, 'overridden': 0},
        'day_rn_gaps': ['MedSurg A -1', 'OPD Medicine -1'],
        'night_20_gaps': [],
        'clinics_open': True,
        'lwbs_20': lwbs20,
        'lwbs_21_partial': lwbs21,
        'opd_visits_20': opd_visits_20,
        'net20': round(net20, 2), 'exp20': round(exp20_tot, 2), 'margin20': round(margin20, 1),
        'ot20': round(ot20_tot, 2), 'cash20': round(cash20, 2),
        'mtd_margin': round(100.0 * (mtd_net - mtd_exp) / mtd_net, 1) if mtd_net else 0,
        'mtd_net': round(mtd_net, 2), 'mtd_exp': round(mtd_exp, 2),
    },
}

(FIN / '_brief_summary.json').write_text(json.dumps(summary, indent=2, default=float))

(FIN / 'SNAPSHOT_SYNC.md').write_text(f"""# Finance SNAPSHOT sync

**Ops SNAPSHOT:** `2026-09-21T07:00:00-05:00` America/Chicago  
**Finance advanced (this refresh):**
- **2026-09-20** closed as **full day** (`is_partial_day=0`) — was morning-only stub.
- **2026-09-21** morning **partial** through 07:00 (`is_partial_day=1`).
- **AR aging** `snapshot_date` → **2026-09-21**.
- Charts under `finance/charts/` refreshed.

**Method:** {tmpl_str} Sunday revenue/expense template scaled to Sun 20 Sep ER+Casualty+OPD wait arrivals ({arr20} ≈ {arr06} on {tmpl_date.day} Sep × {scale20:.4f}); OT from staffing hours × **${OT_RATE:.0f}**. Closed Sep 20 boarding hours set to **{bh20_kpi}h** (continuation from Sep 19 KPI 100.0h; ops still ~10 boarders / 41.2h residual). Boarding contribution = boarded-hours × **EXAMPLE ${BOARD_RATE:.0f}**; LWBS × **EXAMPLE ${LWBS_RATE:.0f}** (encounters LWBS=**{lwbs20}** on 20 Sep). Monday partial scales closed Sun by pre-07 arrival share ({pre21}/{arr20}). Synthetic / de-identified only.

**Last full financial day for CFO briefs:** **20 Sep 2026**. Sep 21 partial is not annualizable. Clinics OPEN Monday.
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
print(f'Sep20 net ${net20:,.0f} exp ${exp20_tot:,.0f} margin {margin20:.1f}% OT ${ot20_tot:,.0f} cash ${cash20:,.0f}')
print(f'Sep21 partial net ${net21:,.0f} exp ${exp21_tot:,.0f} OT ${ot21_tot:,.0f}')
print(f'MTD net ${mtd_net:,.0f} vs bud ${mtd_bud_net:,.0f} ({100*(mtd_net/mtd_bud_net-1):+.1f}%)')
print(f'MTD exp ${mtd_exp:,.0f} vs bud ${mtd_bud_exp:,.0f} ({100*(mtd_exp/mtd_bud_exp-1):+.1f}%)')
print(f'MTD margin {100*(mtd_net-mtd_exp)/mtd_net:.1f}%')
print(f'Board snap {n_board} / {bh_snap:.1f}h → ${bh_snap*BOARD_RATE:,.0f}')
print(f'Top gaps: {top_gaps}')
print('den20', den20, 'mtd_den', mtd_den)
print('kpi flags', kpi[kpi.date.isin(['2026-09-20','2026-09-21'])][['date','is_partial_day','net_revenue','ot_dollars','boarding_hours','lwbs_count']].to_string())
print('DONE')
