"""Advance finance SNAPSHOT to 2026-10-02 07:00: close Oct 1 full, add Oct 2 partial; add interim Oct budget."""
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
SNAP = datetime(2026, 10, 2, 7, 0, tzinfo=TZ)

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

med = pd.read_csv(OUT / 'medications.csv')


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


# --- volumes: Sep 24 Thursday template for Oct 1 Thursday ---
arr24 = day_arrivals_eco(date(2026, 9, 24))
tmpl_date = date(2026, 9, 24)
tmpl_str = '2026-09-24'
if arr24 == 0 or tmpl_str not in set(rev['date']):
    arr24 = day_arrivals_eco(date(2026, 9, 17))
    tmpl_date = date(2026, 9, 17)
    tmpl_str = '2026-09-17'
    print(f'Fallback to Sep 17 Thursday template; arrivals={arr24}')

arr01 = day_arrivals_eco(date(2026, 10, 1))
arr02 = day_arrivals_eco(date(2026, 10, 2))
pre01 = pre07_arrivals(date(2026, 10, 1))
pre02 = pre07_arrivals(date(2026, 10, 2))
scale01 = arr01 / arr24 if arr24 else 1.0
print(f'Template {tmpl_str} arrivals={arr24}, Oct1={arr01}, scale01={scale01:.4f}')
print(f'Oct2 arrivals={arr02}; pre07 Oct1={pre01}, Oct2={pre02}')

# Full-day Oct 1 OT
ot01 = ot_by_cc(date(2026, 10, 1))
# Partial Oct 2 OT: overnight night 1 Oct + day shift 2 Oct known at 07:00
night01 = staff[(staff['shift_date'] == date(2026, 10, 1)) & (staff['shift'] == 'night')]
day02 = staff[(staff['shift_date'] == date(2026, 10, 2)) & (staff['shift'] == 'day')]
ot02 = ot_by_cc_for_rows(pd.concat([night01, day02], ignore_index=True))
print('OT01 full total', round(sum(ot01.values()), 2), ot01)
print('OT02 partial total', round(sum(ot02.values()), 2), ot02)

# Boarding hours closed Oct 1: continue 100.0h (residual still ~10 / 41.2h into Friday)
bh01_kpi = 100.0
n_board, bh_snap = snap_board_hours()
if abs(bh_snap - 41.2) < 0.05:
    bh_snap = 41.2
print('board hrs Oct1 kpi_use', bh01_kpi, 'snap', n_board, round(bh_snap, 1))

# LWBS
s01 = pd.Timestamp(datetime(2026, 10, 1, 0, 0, tzinfo=TZ))
e02 = pd.Timestamp(datetime(2026, 10, 2, 0, 0, tzinfo=TZ))
e02_0700 = pd.Timestamp(SNAP)
day01_enc = enc[(enc['arrival_ts'] >= s01) & (enc['arrival_ts'] < e02)]
lwbs01 = int((day01_enc['current_status'] == 'left_without_being_seen').sum())
part02_enc = enc[(enc['arrival_ts'] >= e02) & (enc['arrival_ts'] < e02_0700)]
lwbs02 = int((part02_enc['current_status'] == 'left_without_being_seen').sum())
print('lwbs01', lwbs01, 'lwbs02', lwbs02)

opd_visits_01 = int((day01_enc['encounter_type'] == 'opd_visit').sum())
opd_visits_02_part = int((part02_enc['encounter_type'] == 'opd_visit').sum())

# --- remove Oct 1 partial stub ---
rev = rev[rev['date'] != '2026-10-01'].copy()
exp = exp[exp['date'] != '2026-10-01'].copy()
kpi = kpi[kpi['date'] != '2026-10-01'].copy()

# --- build Oct 1 full from Thursday template ---
rev_t = rev[rev['date'] == tmpl_str].copy()
exp_t = exp[exp['date'] == tmpl_str].copy()

money_cols = ['gross_charges', 'contractual_adjustments', 'charity_care', 'denials', 'net_revenue', 'cash_collections']
rev01 = rev_t.copy()
rev01['date'] = '2026-10-01'
rev01['is_partial_day'] = 0
for c in money_cols:
    rev01[c] = (rev01[c] * scale01).round(2)
rev01['encounter_count'] = (rev01['encounter_count'] * scale01).round().astype(int)

exp01 = exp_t.copy()
exp01['date'] = '2026-10-01'
exp01['is_partial_day'] = 0
exp01['amount'] = (exp01['amount'] * scale01).round(2)
if 'hours_if_labor' in exp01.columns:
    exp01['hours_if_labor'] = exp01['hours_if_labor'] * scale01

# replace ot_premium with staffing-based; agency $0
exp01 = exp01[exp01['category'] != 'ot_premium'].copy()
exp01.loc[exp01['category'] == 'agency', 'amount'] = 0.0
ot_rows = []
for cc, amt in sorted(ot01.items()):
    if amt <= 0:
        continue
    ot_rows.append({
        'date': '2026-10-01', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 0,
    })
exp01 = pd.concat([exp01, pd.DataFrame(ot_rows)], ignore_index=True)

net01 = float(rev01['net_revenue'].sum())
exp01_tot = float(exp01['amount'].sum())
ot01_tot = float(sum(ot01.values()))
cash01 = float(rev01['cash_collections'].sum())
den01 = float(rev01['denials'].sum())
labor_rn_tech = float(exp01[exp01['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct = 100.0 * labor_rn_tech / net01 if net01 else 0
margin01 = 100.0 * (net01 - exp01_tot) / net01 if net01 else 0
kpi01 = {
    'date': '2026-10-01', 'is_partial_day': 0,
    'net_revenue': round(net01, 2), 'total_expense': round(exp01_tot, 2),
    'operating_margin_pct': round(margin01, 1),
    'labor_as_pct_of_nps': round(labor_pct, 2),
    'ot_dollars': round(ot01_tot, 2),
    'boarding_hours': round(bh01_kpi, 1),
    'boarding_contribution_impact': round(bh01_kpi * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs01,
    'lwbs_estimated_lost_contribution': round(lwbs01 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash01, 2),
}

# --- Oct 2 partial: scale closed Oct 1 by pre-07 share of closed day volumes ---
morning_frac = pre02 / arr01 if arr01 else 0.0
print('morning_frac', morning_frac)

rev02 = rev01.copy()
rev02['date'] = '2026-10-02'
rev02['is_partial_day'] = 1
for c in money_cols:
    rev02[c] = (rev02[c] * morning_frac).round(2)
rev02['encounter_count'] = (rev02['encounter_count'] * morning_frac).round().astype(int)

exp02 = exp01.copy()
exp02['date'] = '2026-10-02'
exp02['is_partial_day'] = 1
exp02['amount'] = (exp02['amount'] * morning_frac).round(2)
if 'hours_if_labor' in exp02.columns:
    exp02['hours_if_labor'] = exp02['hours_if_labor'] * morning_frac
exp02 = exp02[exp02['category'] != 'ot_premium'].copy()
ot02_rows = []
for cc, amt in sorted(ot02.items()):
    if amt <= 0:
        continue
    ot02_rows.append({
        'date': '2026-10-02', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 1,
    })
exp02 = pd.concat([exp02, pd.DataFrame(ot02_rows)], ignore_index=True)

net02 = float(rev02['net_revenue'].sum())
exp02_tot = float(exp02['amount'].sum())
ot02_tot = float(sum(ot02.values()))
cash02 = float(rev02['cash_collections'].sum())
labor02 = float(exp02[exp02['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct02 = 100.0 * labor02 / net02 if net02 else 0
margin02 = 100.0 * (net02 - exp02_tot) / net02 if net02 else 0
kpi02 = {
    'date': '2026-10-02', 'is_partial_day': 1,
    'net_revenue': round(net02, 2), 'total_expense': round(exp02_tot, 2),
    'operating_margin_pct': round(margin02, 1),
    'labor_as_pct_of_nps': round(labor_pct02, 2),
    'ot_dollars': round(ot02_tot, 2),
    'boarding_hours': round(bh_snap, 1),
    'boarding_contribution_impact': round(bh_snap * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs02,
    'lwbs_estimated_lost_contribution': round(lwbs02 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash02, 2),
}

rev = pd.concat([rev, rev01, rev02], ignore_index=True)
exp = pd.concat([exp, exp01, exp02], ignore_index=True)
kpi = pd.concat([kpi, pd.DataFrame([kpi01, kpi02])], ignore_index=True)

# AR aging → 2026-10-02 (small synthetic drift)
ar = ar.copy()
ar['snapshot_date'] = '2026-10-02'
nudge = {
    'medicaid': {'d61_90': 1100, 'total_ar': 1100, 'days_in_ar': 0.1},
    'self_pay': {'d90_plus': 500, 'total_ar': 500, 'days_in_ar': 0.1},
    'commercial': {'current_0_30': 1800, 'total_ar': 1800, 'days_in_ar': -0.1},
    'medicare': {'current_0_30': 900, 'total_ar': 900, 'days_in_ar': 0.0},
}
for payer, deltas in nudge.items():
    m = ar['payer_class'] == payer
    for k, v in deltas.items():
        ar.loc[m, k] = ar.loc[m, k] + v

# --- Budget: add 2026-10 by copying Sep (interim flat placeholder / Sep carry-forward) ---
if '2026-10' not in set(bud['month']):
    oct_bud = bud[bud['month'] == '2026-09'].copy()
    oct_bud['month'] = '2026-10'
    bud = pd.concat([bud, oct_bud], ignore_index=True)
    print('Added interim Oct 2026 budget (Sep carry-forward copy)')
else:
    print('Oct 2026 budget already present')

rev.to_csv(FIN / 'revenue_daily.csv', index=False)
exp.to_csv(FIN / 'expense_daily.csv', index=False)
kpi.to_csv(FIN / 'finance_kpis.csv', index=False)
ar.to_csv(FIN / 'ar_aging.csv', index=False)
bud.to_csv(FIN / 'budget_monthly.csv', index=False)

# --- Oct MTD through Oct 1 only (1/31) ---
mtd_days = 1
days_in_oct = 31
kpi_mtd = kpi[(kpi['date'] >= '2026-10-01') & (kpi['date'] <= '2026-10-01') & (kpi['is_partial_day'] == 0)]
mtd_net = float(kpi_mtd['net_revenue'].sum())
mtd_exp = float(kpi_mtd['total_expense'].sum())
mtd_ot = float(kpi_mtd['ot_dollars'].sum())
mtd_cash = float(kpi_mtd['cash_collections'].sum())
mtd_board_imp = float(kpi_mtd['boarding_contribution_impact'].sum())
mtd_lwbs = int(kpi_mtd['lwbs_count'].sum())
mtd_lwbs_imp = float(kpi_mtd['lwbs_estimated_lost_contribution'].sum())
rev_mtd = rev[(rev['date'] >= '2026-10-01') & (rev['date'] <= '2026-10-01') & (rev['is_partial_day'] == 0)]
exp_mtd = exp[(exp['date'] >= '2026-10-01') & (exp['date'] <= '2026-10-01') & (exp['is_partial_day'] == 0)]
mtd_den = float(rev_mtd['denials'].sum())

oct_bud = bud[bud['month'] == '2026-10']
bud_net = float(oct_bud['budget_net_revenue'].sum())
bud_exp = float(oct_bud['budget_total_expense'].sum())
daily_bud_net = bud_net / days_in_oct
daily_bud_exp = bud_exp / days_in_oct
mtd_bud_net = daily_bud_net * mtd_days
mtd_bud_exp = daily_bud_exp * mtd_days

# Sep full-month close for narrative contrast
kpi_sep = kpi[(kpi['date'] >= '2026-09-01') & (kpi['date'] <= '2026-09-30') & (kpi['is_partial_day'] == 0)]
sep_net = float(kpi_sep['net_revenue'].sum())
sep_exp = float(kpi_sep['total_expense'].sum())
sep_margin = 100.0 * (sep_net - sep_exp) / sep_net if sep_net else 0
sep_ot = float(kpi_sep['ot_dollars'].sum())
sep_cash = float(kpi_sep['cash_collections'].sum())
sep_bud = bud[bud['month'] == '2026-09']
sep_bud_net = float(sep_bud['budget_net_revenue'].sum())
sep_bud_exp = float(sep_bud['budget_total_expense'].sum())

cc_mtd = {}
for cc in sorted(set(rev_mtd['cost_center_id']).union(set(exp_mtd['cost_center_id']))):
    n = float(rev_mtd[rev_mtd['cost_center_id'] == cc]['net_revenue'].sum())
    e = float(exp_mtd[exp_mtd['cost_center_id'] == cc]['amount'].sum())
    cc_mtd[cc] = {'net': n, 'exp': e}

gaps = {}
for _, row in oct_bud.iterrows():
    cc = row['cost_center_id']
    b_net = float(row['budget_net_revenue']) * mtd_days / days_in_oct
    b_exp = float(row['budget_total_expense']) * mtd_days / days_in_oct
    act = cc_mtd.get(cc, {'net': 0.0, 'exp': 0.0})
    gaps[cc] = (act['net'] - act['exp']) - (b_net - b_exp)

gap_sorted = sorted(gaps.items(), key=lambda x: x[1])
top_gaps = {k: v for k, v in gap_sorted[:10]}

ph01 = exp[(exp['date'] == '2026-10-01') & (exp['category'] == 'pharmacy')].groupby('cost_center_id')['amount'].sum().sort_values(ascending=False)

s01_staff = staff[staff['shift_date'] == date(2026, 10, 1)]
shorts01 = s01_staff[s01_staff['actual_rn'] < s01_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
s02_staff = staff[staff['shift_date'] == date(2026, 10, 2)]
shorts02 = s02_staff[s02_staff['actual_rn'] < s02_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
night_shorts01 = night01[night01['actual_rn'] < night01['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
tech_shorts01 = s01_staff[s01_staff['actual_tech'] < s01_staff['budgeted_tech']][['shift', 'unit', 'budgeted_tech', 'actual_tech', 'hours_overtime', 'sick_calls']].to_dict('records')
tech_shorts02 = s02_staff[s02_staff['actual_tech'] < s02_staff['budgeted_tech']][['shift', 'unit', 'budgeted_tech', 'actual_tech', 'hours_overtime', 'sick_calls']].to_dict('records')

# medications / DOT
med01 = med[med['date'] == '2026-10-01']
med02 = med[med['date'] == '2026-10-02']
sur_dot_01 = int(med01[med01['ward_id'] == 'W-SUR']['antibiotic_dot'].iloc[0]) if len(med01[med01['ward_id'] == 'W-SUR']) else None
sur_dot_02 = int(med02[med02['ward_id'] == 'W-SUR']['antibiotic_dot'].iloc[0]) if len(med02[med02['ward_id'] == 'W-SUR']) else None
sur_dot_24 = int(med[(med['date'] == tmpl_str) & (med['ward_id'] == 'W-SUR')]['antibiotic_dot'].iloc[0]) if len(med[(med['date'] == tmpl_str) & (med['ward_id'] == 'W-SUR')]) else None
stockouts_01 = med01[med01['stockout_flags'].notna()][['ward_id', 'stockout_flags']].to_dict('records')
stockouts_02 = med02[med02['stockout_flags'].notna()][['ward_id', 'stockout_flags']].to_dict('records')
cs_01 = med01[med01['controlled_substance_variance_count'] > 0][['ward_id', 'controlled_substance_variance_count']].to_dict('records')
cs_02 = med02[med02['controlled_substance_variance_count'] > 0][['ward_id', 'controlled_substance_variance_count']].to_dict('records')

# prior KPI for narrative (Wed 30 Sep + template Thu 24)
kpi30 = kpi[kpi['date'] == '2026-09-30'].iloc[0]
kpi24 = kpi[kpi['date'] == tmpl_str].iloc[0]

# Load ops brief summary for ops_note
ops_path = OUT / '_ops_brief_summary_2026-10-02.json'
ops = json.loads(ops_path.read_text()) if ops_path.exists() else {}

summary = {
    'net01': net01, 'exp01': exp01_tot, 'margin01': round(margin01, 1),
    'ot01': ot01_tot, 'cash01': cash01, 'labor_pct01': round(labor_pct, 2), 'den01': den01,
    'board_hrs_01': bh01_kpi, 'board_imp_01': bh01_kpi * BOARD_RATE, 'lwbs_01': lwbs01,
    'net02': net02, 'exp02': exp02_tot, 'ot02': ot02_tot,
    'board_hrs_02': bh_snap, 'board_imp_02': bh_snap * BOARD_RATE, 'lwbs_02': lwbs02,
    'n_board_snap': n_board,
    'mtd_net': mtd_net, 'mtd_exp': mtd_exp, 'mtd_ot': mtd_ot, 'mtd_cash': mtd_cash,
    'mtd_board_imp': mtd_board_imp, 'mtd_lwbs': mtd_lwbs, 'mtd_lwbs_imp': mtd_lwbs_imp,
    'mtd_den': mtd_den,
    'mtd_margin': round(100.0 * (mtd_net - mtd_exp) / mtd_net, 1) if mtd_net else 0,
    'daily_bud_net': daily_bud_net, 'daily_bud_exp': daily_bud_exp,
    'mtd_bud_net': mtd_bud_net, 'mtd_bud_exp': mtd_bud_exp,
    'mtd_days': mtd_days, 'days_in_oct': days_in_oct,
    'budget_note': 'Oct 2026 budget = Sep carry-forward (interim flat placeholder); daily = monthly/31',
    'sep_close_net': sep_net, 'sep_close_exp': sep_exp, 'sep_close_margin': round(sep_margin, 1),
    'sep_close_ot': sep_ot, 'sep_close_cash': sep_cash,
    'sep_bud_net': sep_bud_net, 'sep_bud_exp': sep_bud_exp,
    'gaps': top_gaps,
    'cc_mtd': {k: cc_mtd[k] for k in top_gaps if k in cc_mtd},
    'ot01_by_cc': {k: round(v, 2) for k, v in sorted(ot01.items(), key=lambda x: -x[1])},
    'ot02_by_cc': {k: round(v, 2) for k, v in sorted(ot02.items(), key=lambda x: -x[1])},
    'ph01': {k: float(v) for k, v in ph01.items()},
    'ar': ar.to_dict(orient='records'),
    'agency01': float(exp[(exp['date'] == '2026-10-01') & (exp['category'] == 'agency')]['amount'].sum()),
    'shorts01': shorts01, 'shorts02': shorts02, 'night_shorts01': night_shorts01,
    'tech_shorts01': tech_shorts01, 'tech_shorts02': tech_shorts02,
    'scale01': scale01,
    'arr24': arr24, 'arr01': arr01, 'pre02': pre02, 'morning_frac': morning_frac,
    'tmpl_str': tmpl_str,
    'bh01_choice': '100.0h — continuation from Sep 30 KPI 100.0h; ops still ~10 boarders / 41.2h residual overnight into Friday',
    'net30_ref': float(kpi30['net_revenue']),
    'margin30_ref': float(kpi30['operating_margin_pct']),
    'ot30_ref': float(kpi30['ot_dollars']),
    'cash30_ref': float(kpi30['cash_collections']),
    'net24_ref': float(kpi24['net_revenue']),
    'margin24_ref': float(kpi24['operating_margin_pct']),
    'opd_visits_01': opd_visits_01,
    'opd_visits_02_part': opd_visits_02_part,
    'sur_dot_01': sur_dot_01, 'sur_dot_02': sur_dot_02, 'sur_dot_24': sur_dot_24,
    'stockouts_01': stockouts_01, 'stockouts_02': stockouts_02,
    'cs_01': cs_01, 'cs_02': cs_02,
    'ops_note': {
        'snapshot': ops.get('snapshot', '2026-10-02T07:00:00-05:00'),
        'boarders': n_board,
        'board_hrs_snap': bh_snap,
        'board_imp_snap': bh_snap * BOARD_RATE,
        'longest_boarding_h': ops.get('longest_boarding_h', 8.0),
        'median_boarding_h': ops.get('median_boarding_h', 3.6),
        'occ_pct': ops.get('occupancy_pct', 85.4),
        'er_dtp_min': ops.get('er_dtp_min', 40.0),
        'allocations': ops.get('allocations', {'approved': 4, 'proposed': 4, 'alert_no_bed': 2, 'overridden': 0}),
        'day_rn_gaps': ['OPD Medicine -1'],
        'day_tech_gaps': ['Surgical -1'],
        'night_01_gaps': ['HDU -1 RN', 'Isolation -1 RN', 'Pediatrics -1 RN', 'Surgical -1 RN', 'Cardiology -1 tech'],
        'clinics_open': True,
        'lwbs_01': lwbs01,
        'lwbs_02_partial': lwbs02,
        'opd_visits_01': opd_visits_01,
        'net01': round(net01, 2), 'exp01': round(exp01_tot, 2), 'margin01': round(margin01, 1),
        'ot01': round(ot01_tot, 2), 'cash01': round(cash01, 2),
        'mtd_margin': round(100.0 * (mtd_net - mtd_exp) / mtd_net, 1) if mtd_net else 0,
        'mtd_net': round(mtd_net, 2), 'mtd_exp': round(mtd_exp, 2),
    },
}

(FIN / '_brief_summary.json').write_text(json.dumps(summary, indent=2, default=float))

(FIN / 'SNAPSHOT_SYNC.md').write_text(f"""# Finance SNAPSHOT sync

**Ops SNAPSHOT:** `2026-10-02T07:00:00-05:00` America/Chicago  
**Finance advanced (this refresh):**
- **2026-10-01** closed as **full day** (`is_partial_day=0`) — was morning-only stub.
- **2026-10-02** morning **partial** through 07:00 (`is_partial_day=1`).
- **AR aging** `snapshot_date` → **2026-10-02**.
- **Budget:** interim **2026-10** rows added (Sep amounts carry-forward / flat placeholder); daily = monthly / 31.
- Charts under `finance/charts/` refreshed.

**Method:** {tmpl_str} Thursday revenue/expense template scaled to Thu 1 Oct ER+Casualty+OPD wait arrivals ({arr01} ≈ {arr24} on {tmpl_date.day} Sep × {scale01:.4f}); OT from staffing hours × **${OT_RATE:.0f}**. Closed Oct 1 boarding hours set to **{bh01_kpi}h** (continuation from Sep 30 KPI 100.0h; ops still ~10 boarders / 41.2h residual). Boarding contribution = boarded-hours × **EXAMPLE ${BOARD_RATE:.0f}**; LWBS × **EXAMPLE ${LWBS_RATE:.0f}** (encounters LWBS=**{lwbs01}** on 1 Oct). Friday partial scales closed Thu by pre-07 arrival share ({pre02}/{arr01}). Synthetic / de-identified only.

**Last full financial day for CFO briefs:** **1 Oct 2026**. Oct 2 partial is not annualizable. Primary MTD is **Oct MTD (1 Oct only = 1/31)**. Sep full-month close kept for narrative contrast. Clinics **OPEN** Friday — Thursday was also OPEN (OPD {opd_visits_01} visits); residual boarders still hold EXAMPLE contribution at risk.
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

# Mark ops summary finance_advanced
if ops_path.exists():
    ops['finance_advanced'] = True
    ops_path.write_text(json.dumps(ops, indent=2) + '\n')

print('\n=== KEY RESULTS ===')
print(f'Oct01 net ${net01:,.0f} exp ${exp01_tot:,.0f} margin {margin01:.1f}% OT ${ot01_tot:,.0f} cash ${cash01:,.0f}')
print(f'Oct02 partial net ${net02:,.0f} exp ${exp02_tot:,.0f} OT ${ot02_tot:,.0f}')
print(f'Oct MTD net ${mtd_net:,.0f} vs bud ${mtd_bud_net:,.0f} ({100*(mtd_net/mtd_bud_net-1):+.1f}%)')
print(f'Oct MTD exp ${mtd_exp:,.0f} vs bud ${mtd_bud_exp:,.0f} ({100*(mtd_exp/mtd_bud_exp-1):+.1f}%)')
print(f'Oct MTD margin {100*(mtd_net-mtd_exp)/mtd_net:.1f}%')
print(f'Sep close margin {sep_margin:.1f}% net ${sep_net:,.0f}')
print(f'Board snap {n_board} / {bh_snap:.1f}h → ${bh_snap*BOARD_RATE:,.0f}')
print(f'Top gaps: {top_gaps}')
print('den01', den01, 'mtd_den', mtd_den)
print('kpi flags', kpi[kpi.date.isin(['2026-10-01','2026-10-02'])][['date','is_partial_day','net_revenue','ot_dollars','boarding_hours','lwbs_count']].to_string())
print('ph01 top', dict(list(ph01.head(6).items())))
print('sur_dot', sur_dot_01, sur_dot_02, 'vs24', sur_dot_24)
print('ot01_by_cc', dict(sorted(ot01.items(), key=lambda x: -x[1])))
print('ot02_by_cc', dict(sorted(ot02.items(), key=lambda x: -x[1])))
print('shorts01', shorts01)
print('shorts02', shorts02)
print('night_shorts01', night_shorts01)
print('tech_shorts01', tech_shorts01)
print('tech_shorts02', tech_shorts02)
print('opd_visits_01', opd_visits_01, 'lwbs01', lwbs01, 'lwbs02', lwbs02)
print('DONE')
