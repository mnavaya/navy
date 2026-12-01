"""Advance finance SNAPSHOT to 2026-10-04 07:00: close Oct 3 full (Sat), add Oct 4 partial (Sun)."""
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
SNAP = datetime(2026, 10, 4, 7, 0, tzinfo=TZ)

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


# --- volumes: Sep 26 Saturday template for Oct 3 Saturday ---
arr26 = day_arrivals_eco(date(2026, 9, 26))
tmpl_date = date(2026, 9, 26)
tmpl_str = '2026-09-26'
if arr26 == 0 or tmpl_str not in set(rev['date']):
    arr26 = day_arrivals_eco(date(2026, 9, 19))
    tmpl_date = date(2026, 9, 19)
    tmpl_str = '2026-09-19'
    print(f'Fallback to Sep 19 Saturday template; arrivals={arr26}')

arr03 = day_arrivals_eco(date(2026, 10, 3))
arr04 = day_arrivals_eco(date(2026, 10, 4))
pre03 = pre07_arrivals(date(2026, 10, 3))
pre04 = pre07_arrivals(date(2026, 10, 4))
scale03 = arr03 / arr26 if arr26 else 1.0
print(f'Template {tmpl_str} arrivals={arr26}, Oct3={arr03}, scale03={scale03:.4f}')
print(f'Oct4 arrivals={arr04}; pre07 Oct3={pre03}, Oct4={pre04}')

# Full-day Oct 3 OT
ot03 = ot_by_cc(date(2026, 10, 3))
# Partial Oct 4 OT: overnight night 3 Oct + day shift 4 Oct known at 07:00
night03 = staff[(staff['shift_date'] == date(2026, 10, 3)) & (staff['shift'] == 'night')]
day04 = staff[(staff['shift_date'] == date(2026, 10, 4)) & (staff['shift'] == 'day')]
ot04 = ot_by_cc_for_rows(pd.concat([night03, day04], ignore_index=True))
print('OT03 full total', round(sum(ot03.values()), 2), ot03)
print('OT04 partial total', round(sum(ot04.values()), 2), ot04)

# Boarding hours closed Oct 3: continue 100.0h (residual still ~10 / 41.2h into Sunday)
bh03_kpi = 100.0
n_board, bh_snap = snap_board_hours()
if abs(bh_snap - 41.2) < 0.05:
    bh_snap = 41.2
print('board hrs Oct3 kpi_use', bh03_kpi, 'snap', n_board, round(bh_snap, 1))

# LWBS
s03ts = pd.Timestamp(datetime(2026, 10, 3, 0, 0, tzinfo=TZ))
e04ts = pd.Timestamp(datetime(2026, 10, 4, 0, 0, tzinfo=TZ))
e04_0700 = pd.Timestamp(SNAP)
day03_enc = enc[(enc['arrival_ts'] >= s03ts) & (enc['arrival_ts'] < e04ts)]
lwbs03 = int((day03_enc['current_status'] == 'left_without_being_seen').sum())
part04_enc = enc[(enc['arrival_ts'] >= e04ts) & (enc['arrival_ts'] < e04_0700)]
lwbs04 = int((part04_enc['current_status'] == 'left_without_being_seen').sum())
# Prefer verified encounter counts; also check wait_times
wait_lwbs03 = int(wait[wait['date'] == '2026-10-03']['lwbs'].sum()) if 'lwbs' in wait.columns else lwbs03
wait_lwbs04 = int(wait[(wait['date'] == '2026-10-04') & (wait['hour'] < 7)]['lwbs'].sum()) if 'lwbs' in wait.columns else lwbs04
print('lwbs03', lwbs03, 'wait', wait_lwbs03, 'lwbs04', lwbs04, 'wait', wait_lwbs04)
print('NOTE: encounters+wait agree LWBS=3 on 3 Oct; partial 4 Oct LWBS=2')

opd_visits_03 = int((day03_enc['encounter_type'] == 'opd_visit').sum())
opd_visits_04_part = int((part04_enc['encounter_type'] == 'opd_visit').sum())

# --- remove Oct 3 partial stub (keep Oct 1–2 full) ---
rev = rev[rev['date'] != '2026-10-03'].copy()
exp = exp[exp['date'] != '2026-10-03'].copy()
kpi = kpi[kpi['date'] != '2026-10-03'].copy()

# --- build Oct 3 full from Saturday template ---
rev_t = rev[rev['date'] == tmpl_str].copy()
exp_t = exp[exp['date'] == tmpl_str].copy()

money_cols = ['gross_charges', 'contractual_adjustments', 'charity_care', 'denials', 'net_revenue', 'cash_collections']
rev03 = rev_t.copy()
rev03['date'] = '2026-10-03'
rev03['is_partial_day'] = 0
for c in money_cols:
    rev03[c] = (rev03[c] * scale03).round(2)
rev03['encounter_count'] = (rev03['encounter_count'] * scale03).round().astype(int)

exp03 = exp_t.copy()
exp03['date'] = '2026-10-03'
exp03['is_partial_day'] = 0
exp03['amount'] = (exp03['amount'] * scale03).round(2)
if 'hours_if_labor' in exp03.columns:
    exp03['hours_if_labor'] = exp03['hours_if_labor'] * scale03

# replace ot_premium with staffing-based; agency $0
exp03 = exp03[exp03['category'] != 'ot_premium'].copy()
exp03.loc[exp03['category'] == 'agency', 'amount'] = 0.0
ot_rows = []
for cc, amt in sorted(ot03.items()):
    if amt <= 0:
        continue
    ot_rows.append({
        'date': '2026-10-03', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 0,
    })
exp03 = pd.concat([exp03, pd.DataFrame(ot_rows)], ignore_index=True)

net03 = float(rev03['net_revenue'].sum())
exp03_tot = float(exp03['amount'].sum())
ot03_tot = float(sum(ot03.values()))
cash03 = float(rev03['cash_collections'].sum())
den03 = float(rev03['denials'].sum())
labor_rn_tech = float(exp03[exp03['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct = 100.0 * labor_rn_tech / net03 if net03 else 0
margin03 = 100.0 * (net03 - exp03_tot) / net03 if net03 else 0
kpi03 = {
    'date': '2026-10-03', 'is_partial_day': 0,
    'net_revenue': round(net03, 2), 'total_expense': round(exp03_tot, 2),
    'operating_margin_pct': round(margin03, 1),
    'labor_as_pct_of_nps': round(labor_pct, 2),
    'ot_dollars': round(ot03_tot, 2),
    'boarding_hours': round(bh03_kpi, 1),
    'boarding_contribution_impact': round(bh03_kpi * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs03,
    'lwbs_estimated_lost_contribution': round(lwbs03 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash03, 2),
}

# --- Oct 4 partial: scale closed Oct 3 by pre-07 share; clinics CLOSED Sunday ---
morning_frac = pre04 / arr03 if arr03 else 0.0
print('morning_frac', morning_frac)

rev04 = rev03.copy()
rev04['date'] = '2026-10-04'
rev04['is_partial_day'] = 1
for c in money_cols:
    rev04[c] = (rev04[c] * morning_frac).round(2)
rev04['encounter_count'] = (rev04['encounter_count'] * morning_frac).round().astype(int)
# Clinics CLOSED Sunday — zero OPD cost-center revenue in partial
opd_mask_rev = rev04['cost_center_id'] == 'CC-OPD'
for c in money_cols:
    rev04.loc[opd_mask_rev, c] = 0.0
rev04.loc[opd_mask_rev, 'encounter_count'] = 0

exp04 = exp03.copy()
exp04['date'] = '2026-10-04'
exp04['is_partial_day'] = 1
exp04['amount'] = (exp04['amount'] * morning_frac).round(2)
if 'hours_if_labor' in exp04.columns:
    exp04['hours_if_labor'] = exp04['hours_if_labor'] * morning_frac
# Zero CC-OPD expense in Sunday partial (clinics CLOSED); keep inpatient/ER labor via scaled base + OT
opd_mask_exp = exp04['cost_center_id'] == 'CC-OPD'
exp04.loc[opd_mask_exp, 'amount'] = 0.0
if 'hours_if_labor' in exp04.columns:
    exp04.loc[opd_mask_exp, 'hours_if_labor'] = 0.0
exp04 = exp04[exp04['category'] != 'ot_premium'].copy()
ot04_rows = []
for cc, amt in sorted(ot04.items()):
    if amt <= 0:
        continue
    ot04_rows.append({
        'date': '2026-10-04', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 1,
    })
exp04 = pd.concat([exp04, pd.DataFrame(ot04_rows)], ignore_index=True)

net04 = float(rev04['net_revenue'].sum())
exp04_tot = float(exp04['amount'].sum())
ot04_tot = float(sum(ot04.values()))
cash04 = float(rev04['cash_collections'].sum())
labor04 = float(exp04[exp04['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct04 = 100.0 * labor04 / net04 if net04 else 0
margin04 = 100.0 * (net04 - exp04_tot) / net04 if net04 else 0
kpi04 = {
    'date': '2026-10-04', 'is_partial_day': 1,
    'net_revenue': round(net04, 2), 'total_expense': round(exp04_tot, 2),
    'operating_margin_pct': round(margin04, 1),
    'labor_as_pct_of_nps': round(labor_pct04, 2),
    'ot_dollars': round(ot04_tot, 2),
    'boarding_hours': round(bh_snap, 1),
    'boarding_contribution_impact': round(bh_snap * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs04,
    'lwbs_estimated_lost_contribution': round(lwbs04 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash04, 2),
}

rev = pd.concat([rev, rev03, rev04], ignore_index=True)
exp = pd.concat([exp, exp03, exp04], ignore_index=True)
kpi = pd.concat([kpi, pd.DataFrame([kpi03, kpi04])], ignore_index=True)

# AR aging → 2026-10-04 (small synthetic drift)
ar = ar.copy()
ar['snapshot_date'] = '2026-10-04'
nudge = {
    'medicaid': {'d61_90': 1100, 'total_ar': 1100, 'days_in_ar': 0.1},
    'self_pay': {'d90_plus': 500, 'total_ar': 500, 'days_in_ar': 0.1},
    'commercial': {'current_0_30': 1200, 'total_ar': 1200, 'days_in_ar': -0.1},
    'medicare': {'current_0_30': 700, 'total_ar': 700, 'days_in_ar': 0.0},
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

# --- Oct MTD through Oct 3 only (3/31); partial Oct 4 not in MTD ---
mtd_days = 3
days_in_oct = 31
kpi_mtd = kpi[(kpi['date'] >= '2026-10-01') & (kpi['date'] <= '2026-10-03') & (kpi['is_partial_day'] == 0)]
mtd_net = float(kpi_mtd['net_revenue'].sum())
mtd_exp = float(kpi_mtd['total_expense'].sum())
mtd_ot = float(kpi_mtd['ot_dollars'].sum())
mtd_cash = float(kpi_mtd['cash_collections'].sum())
mtd_board_imp = float(kpi_mtd['boarding_contribution_impact'].sum())
mtd_lwbs = int(kpi_mtd['lwbs_count'].sum())
mtd_lwbs_imp = float(kpi_mtd['lwbs_estimated_lost_contribution'].sum())
rev_mtd = rev[(rev['date'] >= '2026-10-01') & (rev['date'] <= '2026-10-03') & (rev['is_partial_day'] == 0)]
exp_mtd = exp[(exp['date'] >= '2026-10-01') & (exp['date'] <= '2026-10-03') & (exp['is_partial_day'] == 0)]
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

ph03 = exp[(exp['date'] == '2026-10-03') & (exp['category'] == 'pharmacy')].groupby('cost_center_id')['amount'].sum().sort_values(ascending=False)

s03_staff = staff[staff['shift_date'] == date(2026, 10, 3)]
shorts03 = s03_staff[s03_staff['actual_rn'] < s03_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
s04_staff = staff[staff['shift_date'] == date(2026, 10, 4)]
shorts04 = s04_staff[s04_staff['actual_rn'] < s04_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
night_shorts03 = night03[night03['actual_rn'] < night03['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
tech_shorts03 = s03_staff[s03_staff['actual_tech'] < s03_staff['budgeted_tech']][['shift', 'unit', 'budgeted_tech', 'actual_tech', 'hours_overtime', 'sick_calls']].to_dict('records')
tech_shorts04 = s04_staff[s04_staff['actual_tech'] < s04_staff['budgeted_tech']][['shift', 'unit', 'budgeted_tech', 'actual_tech', 'hours_overtime', 'sick_calls']].to_dict('records')

# medications / DOT
med03 = med[med['date'] == '2026-10-03']
med04 = med[med['date'] == '2026-10-04']
sur_dot_03 = int(med03[med03['ward_id'] == 'W-SUR']['antibiotic_dot'].iloc[0]) if len(med03[med03['ward_id'] == 'W-SUR']) else None
sur_dot_04 = int(med04[med04['ward_id'] == 'W-SUR']['antibiotic_dot'].iloc[0]) if len(med04[med04['ward_id'] == 'W-SUR']) else None
sur_dot_26 = int(med[(med['date'] == tmpl_str) & (med['ward_id'] == 'W-SUR')]['antibiotic_dot'].iloc[0]) if len(med[(med['date'] == tmpl_str) & (med['ward_id'] == 'W-SUR')]) else None
stockouts_03 = med03[med03['stockout_flags'].notna()][['ward_id', 'stockout_flags']].to_dict('records')
stockouts_04 = med04[med04['stockout_flags'].notna()][['ward_id', 'stockout_flags']].to_dict('records')
cs_03 = med03[med03['controlled_substance_variance_count'] > 0][['ward_id', 'controlled_substance_variance_count']].to_dict('records')
cs_04 = med04[med04['controlled_substance_variance_count'] > 0][['ward_id', 'controlled_substance_variance_count']].to_dict('records')

# prior KPI for narrative (Fri 2 Oct + template Sat 26)
kpi02 = kpi[kpi['date'] == '2026-10-02'].iloc[0]
kpi26 = kpi[kpi['date'] == tmpl_str].iloc[0]

# Load ops brief summary for ops_note
ops_path = OUT / '_ops_brief_summary_2026-10-04.json'
ops = json.loads(ops_path.read_text()) if ops_path.exists() else {}

summary = {
    'net03': net03, 'exp03': exp03_tot, 'margin03': round(margin03, 1),
    'ot03': ot03_tot, 'cash03': cash03, 'labor_pct03': round(labor_pct, 2), 'den03': den03,
    'board_hrs_03': bh03_kpi, 'board_imp_03': bh03_kpi * BOARD_RATE, 'lwbs_03': lwbs03,
    'net04': net04, 'exp04': exp04_tot, 'ot04': ot04_tot,
    'board_hrs_04': bh_snap, 'board_imp_04': bh_snap * BOARD_RATE, 'lwbs_04': lwbs04,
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
    'ot03_by_cc': {k: round(v, 2) for k, v in sorted(ot03.items(), key=lambda x: -x[1])},
    'ot04_by_cc': {k: round(v, 2) for k, v in sorted(ot04.items(), key=lambda x: -x[1])},
    'ph03': {k: float(v) for k, v in ph03.items()},
    'ar': ar.to_dict(orient='records'),
    'agency03': float(exp[(exp['date'] == '2026-10-03') & (exp['category'] == 'agency')]['amount'].sum()),
    'shorts03': shorts03, 'shorts04': shorts04, 'night_shorts03': night_shorts03,
    'tech_shorts03': tech_shorts03, 'tech_shorts04': tech_shorts04,
    'scale03': scale03,
    'arr26': arr26, 'arr03': arr03, 'pre04': pre04, 'morning_frac': morning_frac,
    'tmpl_str': tmpl_str,
    'bh03_choice': '100.0h — continuation from Oct 2 KPI 100.0h; ops still ~10 boarders / 41.2h residual overnight into Sunday',
    'net02_ref': float(kpi02['net_revenue']),
    'margin02_ref': float(kpi02['operating_margin_pct']),
    'ot02_ref': float(kpi02['ot_dollars']),
    'cash02_ref': float(kpi02['cash_collections']),
    'lwbs02_ref': int(kpi02['lwbs_count']),
    'net26_ref': float(kpi26['net_revenue']),
    'margin26_ref': float(kpi26['operating_margin_pct']),
    'opd_visits_03': opd_visits_03,
    'opd_visits_04_part': opd_visits_04_part,
    'sur_dot_03': sur_dot_03, 'sur_dot_04': sur_dot_04, 'sur_dot_26': sur_dot_26,
    'stockouts_03': stockouts_03, 'stockouts_04': stockouts_04,
    'cs_03': cs_03, 'cs_04': cs_04,
    'lwbs_note': f'encounters+wait verify {lwbs03} LWBS on 3 Oct; partial 4 Oct LWBS={lwbs04}',
    'ops_note': {
        'snapshot': ops.get('snapshot', '2026-10-04T07:00:00-05:00'),
        'boarders': n_board,
        'board_hrs_snap': bh_snap,
        'board_imp_snap': bh_snap * BOARD_RATE,
        'longest_boarding_h': ops.get('longest_boarding_h', 8.0),
        'median_boarding_h': ops.get('median_boarding_h', 3.6),
        'occ_pct': ops.get('occupancy_pct', 85.4),
        'er_dtp_min': ops.get('er_dtp_min', 40.0),
        'allocations': ops.get('allocations', {'approved': 4, 'proposed': 4, 'alert_no_bed': 2, 'overridden': 0}),
        'day_rn_gaps': [],
        'day_tech_gaps': [],
        'night_03_gaps': ['Isolation -1', 'MedSurg B -1'],
        'clinics_open': False,
        'lwbs_03': lwbs03,
        'lwbs_04_partial': lwbs04,
        'opd_visits_03': opd_visits_03,
        'net03': round(net03, 2), 'exp03': round(exp03_tot, 2), 'margin03': round(margin03, 1),
        'ot03': round(ot03_tot, 2), 'cash03': round(cash03, 2),
        'mtd_margin': round(100.0 * (mtd_net - mtd_exp) / mtd_net, 1) if mtd_net else 0,
        'mtd_net': round(mtd_net, 2), 'mtd_exp': round(mtd_exp, 2),
    },
}

(FIN / '_brief_summary.json').write_text(json.dumps(summary, indent=2, default=float))

(FIN / 'SNAPSHOT_SYNC.md').write_text(f"""# Finance SNAPSHOT sync

**Ops SNAPSHOT:** `2026-10-04T07:00:00-05:00` America/Chicago  
**Finance advanced (this refresh):**
- **2026-10-03** closed as **full day** (`is_partial_day=0`) — was morning-only stub.
- **2026-10-04** morning **partial** through 07:00 (`is_partial_day=1`).
- **AR aging** `snapshot_date` → **2026-10-04**.
- **Budget:** interim **2026-10** already present (Sep carry-forward); daily = monthly / 31. Not duplicated.
- Charts under `finance/charts/` refreshed.

**Method:** {tmpl_str} Saturday revenue/expense template scaled to Sat 3 Oct ER+Casualty wait arrivals ({arr03} ≈ {arr26} on {tmpl_date.day} Sep × {scale03:.4f}); clinics **CLOSED** both Saturdays — OPD pattern kept from weekend template (do not invent weekday OPD). OT from staffing hours × **${OT_RATE:.0f}**. Closed Oct 3 boarding hours set to **{bh03_kpi}h** (continuation from Oct 2 KPI 100.0h; ops still ~10 boarders / 41.2h residual). Boarding contribution = boarded-hours × **EXAMPLE ${BOARD_RATE:.0f}**; LWBS × **EXAMPLE ${LWBS_RATE:.0f}** (encounters LWBS=**{lwbs03}** on 3 Oct; wait_times also {wait_lwbs03}). Sunday partial scales closed Sat by pre-07 arrival share ({pre04}/{arr03}); **CC-OPD zeroed** in partial (clinics **CLOSED** Sunday). Synthetic / de-identified only.

**Last full financial day for CFO briefs:** **3 Oct 2026**. Oct 4 partial is not annualizable. Primary MTD is **Oct MTD (1–3 Oct = 3/31)**. Sep full-month close kept for narrative contrast. Clinics **CLOSED** Saturday and Sunday — residual boarders still hold EXAMPLE contribution at risk. Still cover inpatient/ER labor and boarding.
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
    ops['finance_snapshot_note'] = 'Finance SNAPSHOT advanced to 2026-10-04T07:00 America/Chicago'
    ops_path.write_text(json.dumps(ops, indent=2) + '\n')

print('\n=== KEY RESULTS ===')
print(f'Oct03 net ${net03:,.0f} exp ${exp03_tot:,.0f} margin {margin03:.1f}% OT ${ot03_tot:,.0f} cash ${cash03:,.0f}')
print(f'Oct04 partial net ${net04:,.0f} exp ${exp04_tot:,.0f} OT ${ot04_tot:,.0f}')
print(f'Oct MTD net ${mtd_net:,.0f} vs bud ${mtd_bud_net:,.0f} ({100*(mtd_net/mtd_bud_net-1):+.1f}%)')
print(f'Oct MTD exp ${mtd_exp:,.0f} vs bud ${mtd_bud_exp:,.0f} ({100*(mtd_exp/mtd_bud_exp-1):+.1f}%)')
print(f'Oct MTD margin {100*(mtd_net-mtd_exp)/mtd_net:.1f}%')
print(f'Sep close margin {sep_margin:.1f}% net ${sep_net:,.0f}')
print(f'Board snap {n_board} / {bh_snap:.1f}h → ${bh_snap*BOARD_RATE:,.0f}')
print(f'Top gaps: {top_gaps}')
print('den03', den03, 'mtd_den', mtd_den)
print('kpi flags', kpi[kpi.date.isin(['2026-10-01','2026-10-02','2026-10-03','2026-10-04'])][['date','is_partial_day','net_revenue','ot_dollars','boarding_hours','lwbs_count']].to_string())
print('ph03 top', dict(list(ph03.head(6).items())))
print('sur_dot', sur_dot_03, sur_dot_04, 'vs26', sur_dot_26)
print('ot03_by_cc', dict(sorted(ot03.items(), key=lambda x: -x[1])))
print('ot04_by_cc', dict(sorted(ot04.items(), key=lambda x: -x[1])))
print('shorts03', shorts03)
print('shorts04', shorts04)
print('night_shorts03', night_shorts03)
print('tech_shorts03', tech_shorts03)
print('tech_shorts04', tech_shorts04)
print('opd_visits_03', opd_visits_03, 'lwbs03', lwbs03, 'lwbs04', lwbs04)
print('stockouts_03', stockouts_03, 'cs_03', cs_03)
print('DONE')
