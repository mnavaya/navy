"""Advance finance SNAPSHOT to 2026-09-23 07:00: close Sep 22 full, add Sep 23 partial."""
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
SNAP = datetime(2026, 9, 23, 7, 0, tzinfo=TZ)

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


# --- volumes: Sep 15 Tuesday template for Sep 22 Tuesday ---
arr15 = day_arrivals_eco(date(2026, 9, 15))
tmpl_date = date(2026, 9, 15)
tmpl_str = '2026-09-15'
if arr15 == 0 or tmpl_str not in set(rev['date']):
    arr15 = day_arrivals_eco(date(2026, 9, 8))
    tmpl_date = date(2026, 9, 8)
    tmpl_str = '2026-09-08'
    print(f'Fallback to Sep 8 Tuesday template; arrivals={arr15}')

arr21 = day_arrivals_eco(date(2026, 9, 21))
arr22 = day_arrivals_eco(date(2026, 9, 22))
pre22 = pre07_arrivals(date(2026, 9, 22))
pre23 = pre07_arrivals(date(2026, 9, 23))
scale22 = arr22 / arr15 if arr15 else 1.0
print(f'Template {tmpl_str} arrivals={arr15}, Sep22={arr22}, scale22={scale22:.4f}')
print(f'Sep21 arrivals={arr21}; pre07 Sep22={pre22}, Sep23={pre23}')

# Full-day Sep 22 OT
ot22 = ot_by_cc(date(2026, 9, 22))
# Partial Sep 23 OT: overnight night 22 Sep + day shift 23 Sep known at 07:00
night22 = staff[(staff['shift_date'] == date(2026, 9, 22)) & (staff['shift'] == 'night')]
day23 = staff[(staff['shift_date'] == date(2026, 9, 23)) & (staff['shift'] == 'day')]
ot23 = ot_by_cc_for_rows(pd.concat([night22, day23], ignore_index=True))
print('OT22 full total', round(sum(ot22.values()), 2), ot22)
print('OT23 partial total', round(sum(ot23.values()), 2), ot23)

# Boarding hours closed Sep 22: continue 100.0h (residual still ~10 / 41.2h into Wednesday)
bh22_kpi = 100.0
n_board, bh_snap = snap_board_hours()
if abs(bh_snap - 41.2) < 0.05:
    bh_snap = 41.2
print('board hrs Sep22 kpi_use', bh22_kpi, 'snap', n_board, round(bh_snap, 1))

# LWBS
s22 = pd.Timestamp(datetime(2026, 9, 22, 0, 0, tzinfo=TZ))
e23 = pd.Timestamp(datetime(2026, 9, 23, 0, 0, tzinfo=TZ))
e23_0700 = pd.Timestamp(SNAP)
day22_enc = enc[(enc['arrival_ts'] >= s22) & (enc['arrival_ts'] < e23)]
lwbs22 = int((day22_enc['current_status'] == 'left_without_being_seen').sum())
part23_enc = enc[(enc['arrival_ts'] >= e23) & (enc['arrival_ts'] < e23_0700)]
lwbs23 = int((part23_enc['current_status'] == 'left_without_being_seen').sum())
print('lwbs22', lwbs22, 'lwbs23', lwbs23)

opd_visits_22 = int((day22_enc['encounter_type'] == 'opd_visit').sum())
opd_visits_23_part = int((part23_enc['encounter_type'] == 'opd_visit').sum())

# --- remove Sep 22 partial stub ---
rev = rev[rev['date'] != '2026-09-22'].copy()
exp = exp[exp['date'] != '2026-09-22'].copy()
kpi = kpi[kpi['date'] != '2026-09-22'].copy()

# --- build Sep 22 full from Tuesday template ---
rev_t = rev[rev['date'] == tmpl_str].copy()
exp_t = exp[exp['date'] == tmpl_str].copy()

money_cols = ['gross_charges', 'contractual_adjustments', 'charity_care', 'denials', 'net_revenue', 'cash_collections']
rev22 = rev_t.copy()
rev22['date'] = '2026-09-22'
rev22['is_partial_day'] = 0
for c in money_cols:
    rev22[c] = (rev22[c] * scale22).round(2)
rev22['encounter_count'] = (rev22['encounter_count'] * scale22).round().astype(int)

exp22 = exp_t.copy()
exp22['date'] = '2026-09-22'
exp22['is_partial_day'] = 0
exp22['amount'] = (exp22['amount'] * scale22).round(2)
if 'hours_if_labor' in exp22.columns:
    exp22['hours_if_labor'] = exp22['hours_if_labor'] * scale22

# replace ot_premium with staffing-based; agency $0
exp22 = exp22[exp22['category'] != 'ot_premium'].copy()
exp22.loc[exp22['category'] == 'agency', 'amount'] = 0.0
ot_rows = []
for cc, amt in sorted(ot22.items()):
    if amt <= 0:
        continue
    ot_rows.append({
        'date': '2026-09-22', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 0,
    })
exp22 = pd.concat([exp22, pd.DataFrame(ot_rows)], ignore_index=True)

net22 = float(rev22['net_revenue'].sum())
exp22_tot = float(exp22['amount'].sum())
ot22_tot = float(sum(ot22.values()))
cash22 = float(rev22['cash_collections'].sum())
den22 = float(rev22['denials'].sum())
labor_rn_tech = float(exp22[exp22['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct = 100.0 * labor_rn_tech / net22 if net22 else 0
margin22 = 100.0 * (net22 - exp22_tot) / net22 if net22 else 0
kpi22 = {
    'date': '2026-09-22', 'is_partial_day': 0,
    'net_revenue': round(net22, 2), 'total_expense': round(exp22_tot, 2),
    'operating_margin_pct': round(margin22, 1),
    'labor_as_pct_of_nps': round(labor_pct, 2),
    'ot_dollars': round(ot22_tot, 2),
    'boarding_hours': round(bh22_kpi, 1),
    'boarding_contribution_impact': round(bh22_kpi * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs22,
    'lwbs_estimated_lost_contribution': round(lwbs22 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash22, 2),
}

# --- Sep 23 partial: scale closed Sep 22 by pre-07 share of closed day volumes ---
morning_frac = pre23 / arr22 if arr22 else 0.0
print('morning_frac', morning_frac)

rev23 = rev22.copy()
rev23['date'] = '2026-09-23'
rev23['is_partial_day'] = 1
for c in money_cols:
    rev23[c] = (rev23[c] * morning_frac).round(2)
rev23['encounter_count'] = (rev23['encounter_count'] * morning_frac).round().astype(int)

exp23 = exp22.copy()
exp23['date'] = '2026-09-23'
exp23['is_partial_day'] = 1
exp23['amount'] = (exp23['amount'] * morning_frac).round(2)
if 'hours_if_labor' in exp23.columns:
    exp23['hours_if_labor'] = exp23['hours_if_labor'] * morning_frac
exp23 = exp23[exp23['category'] != 'ot_premium'].copy()
ot23_rows = []
for cc, amt in sorted(ot23.items()):
    if amt <= 0:
        continue
    ot23_rows.append({
        'date': '2026-09-23', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 1,
    })
exp23 = pd.concat([exp23, pd.DataFrame(ot23_rows)], ignore_index=True)

net23 = float(rev23['net_revenue'].sum())
exp23_tot = float(exp23['amount'].sum())
ot23_tot = float(sum(ot23.values()))
cash23 = float(rev23['cash_collections'].sum())
labor23 = float(exp23[exp23['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct23 = 100.0 * labor23 / net23 if net23 else 0
margin23 = 100.0 * (net23 - exp23_tot) / net23 if net23 else 0
kpi23 = {
    'date': '2026-09-23', 'is_partial_day': 1,
    'net_revenue': round(net23, 2), 'total_expense': round(exp23_tot, 2),
    'operating_margin_pct': round(margin23, 1),
    'labor_as_pct_of_nps': round(labor_pct23, 2),
    'ot_dollars': round(ot23_tot, 2),
    'boarding_hours': round(bh_snap, 1),
    'boarding_contribution_impact': round(bh_snap * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs23,
    'lwbs_estimated_lost_contribution': round(lwbs23 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash23, 2),
}

rev = pd.concat([rev, rev22, rev23], ignore_index=True)
exp = pd.concat([exp, exp22, exp23], ignore_index=True)
kpi = pd.concat([kpi, pd.DataFrame([kpi22, kpi23])], ignore_index=True)

# AR aging → 2026-09-23 (small synthetic drift)
ar = ar.copy()
ar['snapshot_date'] = '2026-09-23'
nudge = {
    'medicaid': {'d61_90': 2100, 'total_ar': 2100, 'days_in_ar': 0.1},
    'self_pay': {'d90_plus': 1100, 'total_ar': 1100, 'days_in_ar': 0.1},
    'commercial': {'current_0_30': 4800, 'total_ar': 4800, 'days_in_ar': -0.1},
    'medicare': {'current_0_30': 1900, 'total_ar': 1900, 'days_in_ar': 0.0},
}
for payer, deltas in nudge.items():
    m = ar['payer_class'] == payer
    for k, v in deltas.items():
        ar.loc[m, k] = ar.loc[m, k] + v

rev.to_csv(FIN / 'revenue_daily.csv', index=False)
exp.to_csv(FIN / 'expense_daily.csv', index=False)
kpi.to_csv(FIN / 'finance_kpis.csv', index=False)
ar.to_csv(FIN / 'ar_aging.csv', index=False)

# --- MTD through Sep 22 (full days only) ---
mtd_days = 22
kpi_mtd = kpi[(kpi['date'] >= '2026-09-01') & (kpi['date'] <= '2026-09-22') & (kpi['is_partial_day'] == 0)]
mtd_net = float(kpi_mtd['net_revenue'].sum())
mtd_exp = float(kpi_mtd['total_expense'].sum())
mtd_ot = float(kpi_mtd['ot_dollars'].sum())
mtd_cash = float(kpi_mtd['cash_collections'].sum())
mtd_board_imp = float(kpi_mtd['boarding_contribution_impact'].sum())
mtd_lwbs = int(kpi_mtd['lwbs_count'].sum())
mtd_lwbs_imp = float(kpi_mtd['lwbs_estimated_lost_contribution'].sum())
rev_mtd = rev[(rev['date'] >= '2026-09-01') & (rev['date'] <= '2026-09-22') & (rev['is_partial_day'] == 0)]
exp_mtd = exp[(exp['date'] >= '2026-09-01') & (exp['date'] <= '2026-09-22') & (exp['is_partial_day'] == 0)]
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

ph22 = exp[(exp['date'] == '2026-09-22') & (exp['category'] == 'pharmacy')].groupby('cost_center_id')['amount'].sum().sort_values(ascending=False)

s22_staff = staff[staff['shift_date'] == date(2026, 9, 22)]
shorts22 = s22_staff[s22_staff['actual_rn'] < s22_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
s23_staff = staff[staff['shift_date'] == date(2026, 9, 23)]
shorts23 = s23_staff[s23_staff['actual_rn'] < s23_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
night_shorts22 = night22[night22['actual_rn'] < night22['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
tech_shorts22 = s22_staff[s22_staff['actual_tech'] < s22_staff['budgeted_tech']][['shift', 'unit', 'budgeted_tech', 'actual_tech', 'hours_overtime', 'sick_calls']].to_dict('records')

# prior KPI for narrative (Mon 21 Sep + template Tue 15)
kpi21 = kpi[kpi['date'] == '2026-09-21'].iloc[0]
kpi15 = kpi[kpi['date'] == tmpl_str].iloc[0]

summary = {
    'net22': net22, 'exp22': exp22_tot, 'margin22': round(margin22, 1),
    'ot22': ot22_tot, 'cash22': cash22, 'labor_pct22': round(labor_pct, 2), 'den22': den22,
    'board_hrs_22': bh22_kpi, 'board_imp_22': bh22_kpi * BOARD_RATE, 'lwbs_22': lwbs22,
    'net23': net23, 'exp23': exp23_tot, 'ot23': ot23_tot,
    'board_hrs_23': bh_snap, 'board_imp_23': bh_snap * BOARD_RATE, 'lwbs_23': lwbs23,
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
    'ot22_by_cc': {k: round(v, 2) for k, v in sorted(ot22.items(), key=lambda x: -x[1])},
    'ot23_by_cc': {k: round(v, 2) for k, v in sorted(ot23.items(), key=lambda x: -x[1])},
    'ph22': {k: float(v) for k, v in ph22.items()},
    'ar': ar.to_dict(orient='records'),
    'agency22': float(exp[(exp['date'] == '2026-09-22') & (exp['category'] == 'agency')]['amount'].sum()),
    'shorts22': shorts22, 'shorts23': shorts23, 'night_shorts22': night_shorts22,
    'tech_shorts22': tech_shorts22,
    'scale22': scale22,
    'arr15': arr15, 'arr22': arr22, 'pre23': pre23, 'morning_frac': morning_frac,
    'tmpl_str': tmpl_str,
    'bh22_choice': '100.0h — continuation from Sep 21 KPI 100.0h; ops still ~10 boarders / 41.2h residual overnight into Wednesday',
    'net21_ref': float(kpi21['net_revenue']),
    'margin21_ref': float(kpi21['operating_margin_pct']),
    'ot21_ref': float(kpi21['ot_dollars']),
    'cash21_ref': float(kpi21['cash_collections']),
    'net15_ref': float(kpi15['net_revenue']),
    'margin15_ref': float(kpi15['operating_margin_pct']),
    'opd_visits_22': opd_visits_22,
    'opd_visits_23_part': opd_visits_23_part,
    'ops_note': {
        'snapshot': '2026-09-23T07:00:00-05:00',
        'boarders': n_board,
        'board_hrs_snap': bh_snap,
        'board_imp_snap': bh_snap * BOARD_RATE,
        'longest_boarding_h': 8.0,
        'median_boarding_h': 3.6,
        'occ_pct': 85.4,
        'er_dtp_min': 40.0,
        'allocations': {'approved': 4, 'proposed': 4, 'alert_no_bed': 2, 'overridden': 0},
        'day_rn_gaps': ['OPD Medicine -1'],
        'night_22_gaps': ['Surgical tech -1 (all RN filled)'],
        'clinics_open': True,
        'lwbs_22': lwbs22,
        'lwbs_23_partial': lwbs23,
        'opd_visits_22': opd_visits_22,
        'net22': round(net22, 2), 'exp22': round(exp22_tot, 2), 'margin22': round(margin22, 1),
        'ot22': round(ot22_tot, 2), 'cash22': round(cash22, 2),
        'mtd_margin': round(100.0 * (mtd_net - mtd_exp) / mtd_net, 1) if mtd_net else 0,
        'mtd_net': round(mtd_net, 2), 'mtd_exp': round(mtd_exp, 2),
    },
}

(FIN / '_brief_summary.json').write_text(json.dumps(summary, indent=2, default=float))

(FIN / 'SNAPSHOT_SYNC.md').write_text(f"""# Finance SNAPSHOT sync

**Ops SNAPSHOT:** `2026-09-23T07:00:00-05:00` America/Chicago  
**Finance advanced (this refresh):**
- **2026-09-22** closed as **full day** (`is_partial_day=0`) — was morning-only stub.
- **2026-09-23** morning **partial** through 07:00 (`is_partial_day=1`).
- **AR aging** `snapshot_date` → **2026-09-23**.
- Charts under `finance/charts/` refreshed.

**Method:** {tmpl_str} Tuesday revenue/expense template scaled to Tue 22 Sep ER+Casualty+OPD wait arrivals ({arr22} ≈ {arr15} on {tmpl_date.day} Sep × {scale22:.4f}); OT from staffing hours × **${OT_RATE:.0f}**. Closed Sep 22 boarding hours set to **{bh22_kpi}h** (continuation from Sep 21 KPI 100.0h; ops still ~10 boarders / 41.2h residual). Boarding contribution = boarded-hours × **EXAMPLE ${BOARD_RATE:.0f}**; LWBS × **EXAMPLE ${LWBS_RATE:.0f}** (encounters LWBS=**{lwbs22}** on 22 Sep). Wednesday partial scales closed Tue by pre-07 arrival share ({pre23}/{arr22}). Synthetic / de-identified only.

**Last full financial day for CFO briefs:** **22 Sep 2026**. Sep 23 partial is not annualizable. Clinics OPEN Wednesday.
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
print(f'Sep22 net ${net22:,.0f} exp ${exp22_tot:,.0f} margin {margin22:.1f}% OT ${ot22_tot:,.0f} cash ${cash22:,.0f}')
print(f'Sep23 partial net ${net23:,.0f} exp ${exp23_tot:,.0f} OT ${ot23_tot:,.0f}')
print(f'MTD net ${mtd_net:,.0f} vs bud ${mtd_bud_net:,.0f} ({100*(mtd_net/mtd_bud_net-1):+.1f}%)')
print(f'MTD exp ${mtd_exp:,.0f} vs bud ${mtd_bud_exp:,.0f} ({100*(mtd_exp/mtd_bud_exp-1):+.1f}%)')
print(f'MTD margin {100*(mtd_net-mtd_exp)/mtd_net:.1f}%')
print(f'Board snap {n_board} / {bh_snap:.1f}h → ${bh_snap*BOARD_RATE:,.0f}')
print(f'Top gaps: {top_gaps}')
print('den22', den22, 'mtd_den', mtd_den)
print('kpi flags', kpi[kpi.date.isin(['2026-09-22','2026-09-23'])][['date','is_partial_day','net_revenue','ot_dollars','boarding_hours','lwbs_count']].to_string())
print('DONE')
