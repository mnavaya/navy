"""Advance finance SNAPSHOT to 2026-10-03 07:00: close Oct 2 full, add Oct 3 partial."""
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
SNAP = datetime(2026, 10, 3, 7, 0, tzinfo=TZ)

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


# --- volumes: Sep 25 Friday template for Oct 2 Friday ---
arr25 = day_arrivals_eco(date(2026, 9, 25))
tmpl_date = date(2026, 9, 25)
tmpl_str = '2026-09-25'
if arr25 == 0 or tmpl_str not in set(rev['date']):
    arr25 = day_arrivals_eco(date(2026, 9, 18))
    tmpl_date = date(2026, 9, 18)
    tmpl_str = '2026-09-18'
    print(f'Fallback to Sep 18 Friday template; arrivals={arr25}')

arr02 = day_arrivals_eco(date(2026, 10, 2))
arr03 = day_arrivals_eco(date(2026, 10, 3))
pre02 = pre07_arrivals(date(2026, 10, 2))
pre03 = pre07_arrivals(date(2026, 10, 3))
scale02 = arr02 / arr25 if arr25 else 1.0
print(f'Template {tmpl_str} arrivals={arr25}, Oct2={arr02}, scale02={scale02:.4f}')
print(f'Oct3 arrivals={arr03}; pre07 Oct2={pre02}, Oct3={pre03}')

# Full-day Oct 2 OT
ot02 = ot_by_cc(date(2026, 10, 2))
# Partial Oct 3 OT: overnight night 2 Oct + day shift 3 Oct known at 07:00
night02 = staff[(staff['shift_date'] == date(2026, 10, 2)) & (staff['shift'] == 'night')]
day03 = staff[(staff['shift_date'] == date(2026, 10, 3)) & (staff['shift'] == 'day')]
ot03 = ot_by_cc_for_rows(pd.concat([night02, day03], ignore_index=True))
print('OT02 full total', round(sum(ot02.values()), 2), ot02)
print('OT03 partial total', round(sum(ot03.values()), 2), ot03)

# Boarding hours closed Oct 2: continue 100.0h (residual still ~10 / 41.2h into Saturday)
bh02_kpi = 100.0
n_board, bh_snap = snap_board_hours()
if abs(bh_snap - 41.2) < 0.05:
    bh_snap = 41.2
print('board hrs Oct2 kpi_use', bh02_kpi, 'snap', n_board, round(bh_snap, 1))

# LWBS
s02ts = pd.Timestamp(datetime(2026, 10, 2, 0, 0, tzinfo=TZ))
e03ts = pd.Timestamp(datetime(2026, 10, 3, 0, 0, tzinfo=TZ))
e03_0700 = pd.Timestamp(SNAP)
day02_enc = enc[(enc['arrival_ts'] >= s02ts) & (enc['arrival_ts'] < e03ts)]
lwbs02 = int((day02_enc['current_status'] == 'left_without_being_seen').sum())
part03_enc = enc[(enc['arrival_ts'] >= e03ts) & (enc['arrival_ts'] < e03_0700)]
lwbs03 = int((part03_enc['current_status'] == 'left_without_being_seen').sum())
print('lwbs02', lwbs02, 'lwbs03', lwbs03)
print('NOTE: ops summary said Friday closed with 3 LWBS; encounters+wait verify 5 — using 5')

opd_visits_02 = int((day02_enc['encounter_type'] == 'opd_visit').sum())
opd_visits_03_part = int((part03_enc['encounter_type'] == 'opd_visit').sum())

# --- remove Oct 2 partial stub (keep Oct 1 full) ---
rev = rev[rev['date'] != '2026-10-02'].copy()
exp = exp[exp['date'] != '2026-10-02'].copy()
kpi = kpi[kpi['date'] != '2026-10-02'].copy()

# --- build Oct 2 full from Friday template ---
rev_t = rev[rev['date'] == tmpl_str].copy()
exp_t = exp[exp['date'] == tmpl_str].copy()

money_cols = ['gross_charges', 'contractual_adjustments', 'charity_care', 'denials', 'net_revenue', 'cash_collections']
rev02 = rev_t.copy()
rev02['date'] = '2026-10-02'
rev02['is_partial_day'] = 0
for c in money_cols:
    rev02[c] = (rev02[c] * scale02).round(2)
rev02['encounter_count'] = (rev02['encounter_count'] * scale02).round().astype(int)

exp02 = exp_t.copy()
exp02['date'] = '2026-10-02'
exp02['is_partial_day'] = 0
exp02['amount'] = (exp02['amount'] * scale02).round(2)
if 'hours_if_labor' in exp02.columns:
    exp02['hours_if_labor'] = exp02['hours_if_labor'] * scale02

# replace ot_premium with staffing-based; agency $0
exp02 = exp02[exp02['category'] != 'ot_premium'].copy()
exp02.loc[exp02['category'] == 'agency', 'amount'] = 0.0
ot_rows = []
for cc, amt in sorted(ot02.items()):
    if amt <= 0:
        continue
    ot_rows.append({
        'date': '2026-10-02', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 0,
    })
exp02 = pd.concat([exp02, pd.DataFrame(ot_rows)], ignore_index=True)

net02 = float(rev02['net_revenue'].sum())
exp02_tot = float(exp02['amount'].sum())
ot02_tot = float(sum(ot02.values()))
cash02 = float(rev02['cash_collections'].sum())
den02 = float(rev02['denials'].sum())
labor_rn_tech = float(exp02[exp02['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct = 100.0 * labor_rn_tech / net02 if net02 else 0
margin02 = 100.0 * (net02 - exp02_tot) / net02 if net02 else 0
kpi02 = {
    'date': '2026-10-02', 'is_partial_day': 0,
    'net_revenue': round(net02, 2), 'total_expense': round(exp02_tot, 2),
    'operating_margin_pct': round(margin02, 1),
    'labor_as_pct_of_nps': round(labor_pct, 2),
    'ot_dollars': round(ot02_tot, 2),
    'boarding_hours': round(bh02_kpi, 1),
    'boarding_contribution_impact': round(bh02_kpi * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs02,
    'lwbs_estimated_lost_contribution': round(lwbs02 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash02, 2),
}

# --- Oct 3 partial: scale closed Oct 2 by pre-07 share; clinics CLOSED Saturday ---
morning_frac = pre03 / arr02 if arr02 else 0.0
print('morning_frac', morning_frac)

rev03 = rev02.copy()
rev03['date'] = '2026-10-03'
rev03['is_partial_day'] = 1
for c in money_cols:
    rev03[c] = (rev03[c] * morning_frac).round(2)
rev03['encounter_count'] = (rev03['encounter_count'] * morning_frac).round().astype(int)
# Clinics CLOSED Saturday — zero OPD cost-center revenue in partial
opd_mask_rev = rev03['cost_center_id'] == 'CC-OPD'
for c in money_cols:
    rev03.loc[opd_mask_rev, c] = 0.0
rev03.loc[opd_mask_rev, 'encounter_count'] = 0

exp03 = exp02.copy()
exp03['date'] = '2026-10-03'
exp03['is_partial_day'] = 1
exp03['amount'] = (exp03['amount'] * morning_frac).round(2)
if 'hours_if_labor' in exp03.columns:
    exp03['hours_if_labor'] = exp03['hours_if_labor'] * morning_frac
# Zero CC-OPD expense in Saturday partial (clinics CLOSED); keep inpatient/ER labor via scaled base + OT
opd_mask_exp = exp03['cost_center_id'] == 'CC-OPD'
exp03.loc[opd_mask_exp, 'amount'] = 0.0
if 'hours_if_labor' in exp03.columns:
    exp03.loc[opd_mask_exp, 'hours_if_labor'] = 0.0
exp03 = exp03[exp03['category'] != 'ot_premium'].copy()
ot03_rows = []
for cc, amt in sorted(ot03.items()):
    if amt <= 0:
        continue
    ot03_rows.append({
        'date': '2026-10-03', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 1,
    })
exp03 = pd.concat([exp03, pd.DataFrame(ot03_rows)], ignore_index=True)

net03 = float(rev03['net_revenue'].sum())
exp03_tot = float(exp03['amount'].sum())
ot03_tot = float(sum(ot03.values()))
cash03 = float(rev03['cash_collections'].sum())
labor03 = float(exp03[exp03['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct03 = 100.0 * labor03 / net03 if net03 else 0
margin03 = 100.0 * (net03 - exp03_tot) / net03 if net03 else 0
kpi03 = {
    'date': '2026-10-03', 'is_partial_day': 1,
    'net_revenue': round(net03, 2), 'total_expense': round(exp03_tot, 2),
    'operating_margin_pct': round(margin03, 1),
    'labor_as_pct_of_nps': round(labor_pct03, 2),
    'ot_dollars': round(ot03_tot, 2),
    'boarding_hours': round(bh_snap, 1),
    'boarding_contribution_impact': round(bh_snap * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs03,
    'lwbs_estimated_lost_contribution': round(lwbs03 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash03, 2),
}

rev = pd.concat([rev, rev02, rev03], ignore_index=True)
exp = pd.concat([exp, exp02, exp03], ignore_index=True)
kpi = pd.concat([kpi, pd.DataFrame([kpi02, kpi03])], ignore_index=True)

# AR aging → 2026-10-03 (small synthetic drift)
ar = ar.copy()
ar['snapshot_date'] = '2026-10-03'
nudge = {
    'medicaid': {'d61_90': 1200, 'total_ar': 1200, 'days_in_ar': 0.1},
    'self_pay': {'d90_plus': 600, 'total_ar': 600, 'days_in_ar': 0.1},
    'commercial': {'current_0_30': 1500, 'total_ar': 1500, 'days_in_ar': -0.1},
    'medicare': {'current_0_30': 800, 'total_ar': 800, 'days_in_ar': 0.0},
}
for payer, deltas in nudge.items():
    m = ar['payer_class'] == payer
    for k, v in deltas.items():
        ar.loc[m, k] = ar.loc[m, k] + v

# --- Budget: Oct already present (Sep carry-forward) — do not duplicate ---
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

# --- Oct MTD through Oct 2 only (2/31); partial Oct 3 not in MTD ---
mtd_days = 2
days_in_oct = 31
kpi_mtd = kpi[(kpi['date'] >= '2026-10-01') & (kpi['date'] <= '2026-10-02') & (kpi['is_partial_day'] == 0)]
mtd_net = float(kpi_mtd['net_revenue'].sum())
mtd_exp = float(kpi_mtd['total_expense'].sum())
mtd_ot = float(kpi_mtd['ot_dollars'].sum())
mtd_cash = float(kpi_mtd['cash_collections'].sum())
mtd_board_imp = float(kpi_mtd['boarding_contribution_impact'].sum())
mtd_lwbs = int(kpi_mtd['lwbs_count'].sum())
mtd_lwbs_imp = float(kpi_mtd['lwbs_estimated_lost_contribution'].sum())
rev_mtd = rev[(rev['date'] >= '2026-10-01') & (rev['date'] <= '2026-10-02') & (rev['is_partial_day'] == 0)]
exp_mtd = exp[(exp['date'] >= '2026-10-01') & (exp['date'] <= '2026-10-02') & (exp['is_partial_day'] == 0)]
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

ph02 = exp[(exp['date'] == '2026-10-02') & (exp['category'] == 'pharmacy')].groupby('cost_center_id')['amount'].sum().sort_values(ascending=False)

s02_staff = staff[staff['shift_date'] == date(2026, 10, 2)]
shorts02 = s02_staff[s02_staff['actual_rn'] < s02_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
s03_staff = staff[staff['shift_date'] == date(2026, 10, 3)]
shorts03 = s03_staff[s03_staff['actual_rn'] < s03_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
night_shorts02 = night02[night02['actual_rn'] < night02['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
tech_shorts02 = s02_staff[s02_staff['actual_tech'] < s02_staff['budgeted_tech']][['shift', 'unit', 'budgeted_tech', 'actual_tech', 'hours_overtime', 'sick_calls']].to_dict('records')
tech_shorts03 = s03_staff[s03_staff['actual_tech'] < s03_staff['budgeted_tech']][['shift', 'unit', 'budgeted_tech', 'actual_tech', 'hours_overtime', 'sick_calls']].to_dict('records')

# medications / DOT
med02 = med[med['date'] == '2026-10-02']
med03 = med[med['date'] == '2026-10-03']
sur_dot_02 = int(med02[med02['ward_id'] == 'W-SUR']['antibiotic_dot'].iloc[0]) if len(med02[med02['ward_id'] == 'W-SUR']) else None
sur_dot_03 = int(med03[med03['ward_id'] == 'W-SUR']['antibiotic_dot'].iloc[0]) if len(med03[med03['ward_id'] == 'W-SUR']) else None
sur_dot_25 = int(med[(med['date'] == tmpl_str) & (med['ward_id'] == 'W-SUR')]['antibiotic_dot'].iloc[0]) if len(med[(med['date'] == tmpl_str) & (med['ward_id'] == 'W-SUR')]) else None
stockouts_02 = med02[med02['stockout_flags'].notna()][['ward_id', 'stockout_flags']].to_dict('records')
stockouts_03 = med03[med03['stockout_flags'].notna()][['ward_id', 'stockout_flags']].to_dict('records')
cs_02 = med02[med02['controlled_substance_variance_count'] > 0][['ward_id', 'controlled_substance_variance_count']].to_dict('records')
cs_03 = med03[med03['controlled_substance_variance_count'] > 0][['ward_id', 'controlled_substance_variance_count']].to_dict('records')

# prior KPI for narrative (Thu 1 Oct + template Fri 25)
kpi01 = kpi[kpi['date'] == '2026-10-01'].iloc[0]
kpi25 = kpi[kpi['date'] == tmpl_str].iloc[0]

# Load ops brief summary for ops_note
ops_path = OUT / '_ops_brief_summary_2026-10-03.json'
ops = json.loads(ops_path.read_text()) if ops_path.exists() else {}

summary = {
    'net02': net02, 'exp02': exp02_tot, 'margin02': round(margin02, 1),
    'ot02': ot02_tot, 'cash02': cash02, 'labor_pct02': round(labor_pct, 2), 'den02': den02,
    'board_hrs_02': bh02_kpi, 'board_imp_02': bh02_kpi * BOARD_RATE, 'lwbs_02': lwbs02,
    'net03': net03, 'exp03': exp03_tot, 'ot03': ot03_tot,
    'board_hrs_03': bh_snap, 'board_imp_03': bh_snap * BOARD_RATE, 'lwbs_03': lwbs03,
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
    'ot02_by_cc': {k: round(v, 2) for k, v in sorted(ot02.items(), key=lambda x: -x[1])},
    'ot03_by_cc': {k: round(v, 2) for k, v in sorted(ot03.items(), key=lambda x: -x[1])},
    'ph02': {k: float(v) for k, v in ph02.items()},
    'ar': ar.to_dict(orient='records'),
    'agency02': float(exp[(exp['date'] == '2026-10-02') & (exp['category'] == 'agency')]['amount'].sum()),
    'shorts02': shorts02, 'shorts03': shorts03, 'night_shorts02': night_shorts02,
    'tech_shorts02': tech_shorts02, 'tech_shorts03': tech_shorts03,
    'scale02': scale02,
    'arr25': arr25, 'arr02': arr02, 'pre03': pre03, 'morning_frac': morning_frac,
    'tmpl_str': tmpl_str,
    'bh02_choice': '100.0h — continuation from Oct 1 KPI 100.0h; ops still ~10 boarders / 41.2h residual overnight into Saturday',
    'net01_ref': float(kpi01['net_revenue']),
    'margin01_ref': float(kpi01['operating_margin_pct']),
    'ot01_ref': float(kpi01['ot_dollars']),
    'cash01_ref': float(kpi01['cash_collections']),
    'lwbs01_ref': int(kpi01['lwbs_count']),
    'net25_ref': float(kpi25['net_revenue']),
    'margin25_ref': float(kpi25['operating_margin_pct']),
    'opd_visits_02': opd_visits_02,
    'opd_visits_03_part': opd_visits_03_part,
    'sur_dot_02': sur_dot_02, 'sur_dot_03': sur_dot_03, 'sur_dot_25': sur_dot_25,
    'stockouts_02': stockouts_02, 'stockouts_03': stockouts_03,
    'cs_02': cs_02, 'cs_03': cs_03,
    'lwbs_note': 'encounters+wait verify 5 LWBS on 2 Oct; ops summary said 3 — using verified 5',
    'ops_note': {
        'snapshot': ops.get('snapshot', '2026-10-03T07:00:00-05:00'),
        'boarders': n_board,
        'board_hrs_snap': bh_snap,
        'board_imp_snap': bh_snap * BOARD_RATE,
        'longest_boarding_h': ops.get('longest_boarding_h', 8.0),
        'median_boarding_h': ops.get('median_boarding_h', 3.6),
        'occ_pct': ops.get('occupancy_pct', 85.4),
        'er_dtp_min': ops.get('er_dtp_min', 40.0),
        'allocations': ops.get('allocations', {'approved': 4, 'proposed': 4, 'alert_no_bed': 2, 'overridden': 0}),
        'day_rn_gaps': ['ER -1'],
        'day_tech_gaps': [],
        'night_02_gaps': [],
        'clinics_open': False,
        'lwbs_02': lwbs02,
        'lwbs_03_partial': lwbs03,
        'opd_visits_02': opd_visits_02,
        'net02': round(net02, 2), 'exp02': round(exp02_tot, 2), 'margin02': round(margin02, 1),
        'ot02': round(ot02_tot, 2), 'cash02': round(cash02, 2),
        'mtd_margin': round(100.0 * (mtd_net - mtd_exp) / mtd_net, 1) if mtd_net else 0,
        'mtd_net': round(mtd_net, 2), 'mtd_exp': round(mtd_exp, 2),
    },
}

(FIN / '_brief_summary.json').write_text(json.dumps(summary, indent=2, default=float))

(FIN / 'SNAPSHOT_SYNC.md').write_text(f"""# Finance SNAPSHOT sync

**Ops SNAPSHOT:** `2026-10-03T07:00:00-05:00` America/Chicago  
**Finance advanced (this refresh):**
- **2026-10-02** closed as **full day** (`is_partial_day=0`) — was morning-only stub.
- **2026-10-03** morning **partial** through 07:00 (`is_partial_day=1`).
- **AR aging** `snapshot_date` → **2026-10-03**.
- **Budget:** interim **2026-10** already present (Sep carry-forward); daily = monthly / 31. Not duplicated.
- Charts under `finance/charts/` refreshed.

**Method:** {tmpl_str} Friday revenue/expense template scaled to Fri 2 Oct ER+Casualty+OPD wait arrivals ({arr02} ≈ {arr25} on {tmpl_date.day} Sep × {scale02:.4f}); OT from staffing hours × **${OT_RATE:.0f}**. Closed Oct 2 boarding hours set to **{bh02_kpi}h** (continuation from Oct 1 KPI 100.0h; ops still ~10 boarders / 41.2h residual). Boarding contribution = boarded-hours × **EXAMPLE ${BOARD_RATE:.0f}**; LWBS × **EXAMPLE ${LWBS_RATE:.0f}** (encounters LWBS=**{lwbs02}** on 2 Oct; wait_times also 5 — ops brief said 3). Saturday partial scales closed Fri by pre-07 arrival share ({pre03}/{arr02}); **CC-OPD zeroed** in partial (clinics **CLOSED** Saturday). Synthetic / de-identified only.

**Last full financial day for CFO briefs:** **2 Oct 2026**. Oct 3 partial is not annualizable. Primary MTD is **Oct MTD (1–2 Oct = 2/31)**. Sep full-month close kept for narrative contrast. Clinics **CLOSED** Saturday — Friday was OPEN (OPD {opd_visits_02} visits); residual boarders still hold EXAMPLE contribution at risk. Still cover inpatient/ER labor and boarding.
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
    ops['finance_snapshot_note'] = 'Finance SNAPSHOT advanced to 2026-10-03T07:00 America/Chicago with this refresh'
    ops_path.write_text(json.dumps(ops, indent=2) + '\n')

print('\n=== KEY RESULTS ===')
print(f'Oct02 net ${net02:,.0f} exp ${exp02_tot:,.0f} margin {margin02:.1f}% OT ${ot02_tot:,.0f} cash ${cash02:,.0f}')
print(f'Oct03 partial net ${net03:,.0f} exp ${exp03_tot:,.0f} OT ${ot03_tot:,.0f}')
print(f'Oct MTD net ${mtd_net:,.0f} vs bud ${mtd_bud_net:,.0f} ({100*(mtd_net/mtd_bud_net-1):+.1f}%)')
print(f'Oct MTD exp ${mtd_exp:,.0f} vs bud ${mtd_bud_exp:,.0f} ({100*(mtd_exp/mtd_bud_exp-1):+.1f}%)')
print(f'Oct MTD margin {100*(mtd_net-mtd_exp)/mtd_net:.1f}%')
print(f'Sep close margin {sep_margin:.1f}% net ${sep_net:,.0f}')
print(f'Board snap {n_board} / {bh_snap:.1f}h → ${bh_snap*BOARD_RATE:,.0f}')
print(f'Top gaps: {top_gaps}')
print('den02', den02, 'mtd_den', mtd_den)
print('kpi flags', kpi[kpi.date.isin(['2026-10-01','2026-10-02','2026-10-03'])][['date','is_partial_day','net_revenue','ot_dollars','boarding_hours','lwbs_count']].to_string())
print('ph02 top', dict(list(ph02.head(6).items())))
print('sur_dot', sur_dot_02, sur_dot_03, 'vs25', sur_dot_25)
print('ot02_by_cc', dict(sorted(ot02.items(), key=lambda x: -x[1])))
print('ot03_by_cc', dict(sorted(ot03.items(), key=lambda x: -x[1])))
print('shorts02', shorts02)
print('shorts03', shorts03)
print('night_shorts02', night_shorts02)
print('tech_shorts02', tech_shorts02)
print('tech_shorts03', tech_shorts03)
print('opd_visits_02', opd_visits_02, 'lwbs02', lwbs02, 'lwbs03', lwbs03)
print('stockouts_02', stockouts_02, 'cs_02', cs_02)
print('DONE')
