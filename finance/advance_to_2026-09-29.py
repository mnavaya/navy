"""Advance finance SNAPSHOT to 2026-09-29 07:00: close Sep 28 full, add Sep 29 partial."""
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
SNAP = datetime(2026, 9, 29, 7, 0, tzinfo=TZ)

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


# --- volumes: Sep 21 Monday template for Sep 28 Monday ---
arr21 = day_arrivals_eco(date(2026, 9, 21))
tmpl_date = date(2026, 9, 21)
tmpl_str = '2026-09-21'
if arr21 == 0 or tmpl_str not in set(rev['date']):
    arr21 = day_arrivals_eco(date(2026, 9, 14))
    tmpl_date = date(2026, 9, 14)
    tmpl_str = '2026-09-14'
    print(f'Fallback to Sep 14 Monday template; arrivals={arr21}')

arr27 = day_arrivals_eco(date(2026, 9, 27))
arr28 = day_arrivals_eco(date(2026, 9, 28))
pre28 = pre07_arrivals(date(2026, 9, 28))
pre29 = pre07_arrivals(date(2026, 9, 29))
scale28 = arr28 / arr21 if arr21 else 1.0
print(f'Template {tmpl_str} arrivals={arr21}, Sep28={arr28}, scale28={scale28:.4f}')
print(f'Sep27 arrivals={arr27}; pre07 Sep28={pre28}, Sep29={pre29}')

# Full-day Sep 28 OT
ot28 = ot_by_cc(date(2026, 9, 28))
# Partial Sep 29 OT: overnight night 28 Sep + day shift 29 Sep known at 07:00
night28 = staff[(staff['shift_date'] == date(2026, 9, 28)) & (staff['shift'] == 'night')]
day29 = staff[(staff['shift_date'] == date(2026, 9, 29)) & (staff['shift'] == 'day')]
ot29 = ot_by_cc_for_rows(pd.concat([night28, day29], ignore_index=True))
print('OT28 full total', round(sum(ot28.values()), 2), ot28)
print('OT29 partial total', round(sum(ot29.values()), 2), ot29)

# Boarding hours closed Sep 28: continue 100.0h (residual still ~10 / 41.2h into Tuesday)
bh28_kpi = 100.0
n_board, bh_snap = snap_board_hours()
if abs(bh_snap - 41.2) < 0.05:
    bh_snap = 41.2
print('board hrs Sep28 kpi_use', bh28_kpi, 'snap', n_board, round(bh_snap, 1))

# LWBS
s28 = pd.Timestamp(datetime(2026, 9, 28, 0, 0, tzinfo=TZ))
e29 = pd.Timestamp(datetime(2026, 9, 29, 0, 0, tzinfo=TZ))
e29_0700 = pd.Timestamp(SNAP)
day28_enc = enc[(enc['arrival_ts'] >= s28) & (enc['arrival_ts'] < e29)]
lwbs28 = int((day28_enc['current_status'] == 'left_without_being_seen').sum())
part29_enc = enc[(enc['arrival_ts'] >= e29) & (enc['arrival_ts'] < e29_0700)]
lwbs29 = int((part29_enc['current_status'] == 'left_without_being_seen').sum())
print('lwbs28', lwbs28, 'lwbs29', lwbs29)

opd_visits_28 = int((day28_enc['encounter_type'] == 'opd_visit').sum())
opd_visits_29_part = int((part29_enc['encounter_type'] == 'opd_visit').sum())

# --- remove Sep 28 partial stub ---
rev = rev[rev['date'] != '2026-09-28'].copy()
exp = exp[exp['date'] != '2026-09-28'].copy()
kpi = kpi[kpi['date'] != '2026-09-28'].copy()

# --- build Sep 28 full from Monday template ---
rev_t = rev[rev['date'] == tmpl_str].copy()
exp_t = exp[exp['date'] == tmpl_str].copy()

money_cols = ['gross_charges', 'contractual_adjustments', 'charity_care', 'denials', 'net_revenue', 'cash_collections']
rev28 = rev_t.copy()
rev28['date'] = '2026-09-28'
rev28['is_partial_day'] = 0
for c in money_cols:
    rev28[c] = (rev28[c] * scale28).round(2)
rev28['encounter_count'] = (rev28['encounter_count'] * scale28).round().astype(int)

exp28 = exp_t.copy()
exp28['date'] = '2026-09-28'
exp28['is_partial_day'] = 0
exp28['amount'] = (exp28['amount'] * scale28).round(2)
if 'hours_if_labor' in exp28.columns:
    exp28['hours_if_labor'] = exp28['hours_if_labor'] * scale28

# replace ot_premium with staffing-based; agency $0
exp28 = exp28[exp28['category'] != 'ot_premium'].copy()
exp28.loc[exp28['category'] == 'agency', 'amount'] = 0.0
ot_rows = []
for cc, amt in sorted(ot28.items()):
    if amt <= 0:
        continue
    ot_rows.append({
        'date': '2026-09-28', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 0,
    })
exp28 = pd.concat([exp28, pd.DataFrame(ot_rows)], ignore_index=True)

net28 = float(rev28['net_revenue'].sum())
exp28_tot = float(exp28['amount'].sum())
ot28_tot = float(sum(ot28.values()))
cash28 = float(rev28['cash_collections'].sum())
den28 = float(rev28['denials'].sum())
labor_rn_tech = float(exp28[exp28['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct = 100.0 * labor_rn_tech / net28 if net28 else 0
margin28 = 100.0 * (net28 - exp28_tot) / net28 if net28 else 0
kpi28 = {
    'date': '2026-09-28', 'is_partial_day': 0,
    'net_revenue': round(net28, 2), 'total_expense': round(exp28_tot, 2),
    'operating_margin_pct': round(margin28, 1),
    'labor_as_pct_of_nps': round(labor_pct, 2),
    'ot_dollars': round(ot28_tot, 2),
    'boarding_hours': round(bh28_kpi, 1),
    'boarding_contribution_impact': round(bh28_kpi * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs28,
    'lwbs_estimated_lost_contribution': round(lwbs28 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash28, 2),
}

# --- Sep 29 partial: scale closed Sep 28 by pre-07 share of closed day volumes ---
morning_frac = pre29 / arr28 if arr28 else 0.0
print('morning_frac', morning_frac)

rev29 = rev28.copy()
rev29['date'] = '2026-09-29'
rev29['is_partial_day'] = 1
for c in money_cols:
    rev29[c] = (rev29[c] * morning_frac).round(2)
rev29['encounter_count'] = (rev29['encounter_count'] * morning_frac).round().astype(int)

exp29 = exp28.copy()
exp29['date'] = '2026-09-29'
exp29['is_partial_day'] = 1
exp29['amount'] = (exp29['amount'] * morning_frac).round(2)
if 'hours_if_labor' in exp29.columns:
    exp29['hours_if_labor'] = exp29['hours_if_labor'] * morning_frac
exp29 = exp29[exp29['category'] != 'ot_premium'].copy()
ot29_rows = []
for cc, amt in sorted(ot29.items()):
    if amt <= 0:
        continue
    ot29_rows.append({
        'date': '2026-09-29', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 1,
    })
exp29 = pd.concat([exp29, pd.DataFrame(ot29_rows)], ignore_index=True)

net29 = float(rev29['net_revenue'].sum())
exp29_tot = float(exp29['amount'].sum())
ot29_tot = float(sum(ot29.values()))
cash29 = float(rev29['cash_collections'].sum())
labor29 = float(exp29[exp29['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct29 = 100.0 * labor29 / net29 if net29 else 0
margin29 = 100.0 * (net29 - exp29_tot) / net29 if net29 else 0
kpi29 = {
    'date': '2026-09-29', 'is_partial_day': 1,
    'net_revenue': round(net29, 2), 'total_expense': round(exp29_tot, 2),
    'operating_margin_pct': round(margin29, 1),
    'labor_as_pct_of_nps': round(labor_pct29, 2),
    'ot_dollars': round(ot29_tot, 2),
    'boarding_hours': round(bh_snap, 1),
    'boarding_contribution_impact': round(bh_snap * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs29,
    'lwbs_estimated_lost_contribution': round(lwbs29 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash29, 2),
}

rev = pd.concat([rev, rev28, rev29], ignore_index=True)
exp = pd.concat([exp, exp28, exp29], ignore_index=True)
kpi = pd.concat([kpi, pd.DataFrame([kpi28, kpi29])], ignore_index=True)

# AR aging → 2026-09-29 (small synthetic drift)
ar = ar.copy()
ar['snapshot_date'] = '2026-09-29'
nudge = {
    'medicaid': {'d61_90': 1400, 'total_ar': 1400, 'days_in_ar': 0.1},
    'self_pay': {'d90_plus': 900, 'total_ar': 900, 'days_in_ar': 0.1},
    'commercial': {'current_0_30': 2800, 'total_ar': 2800, 'days_in_ar': -0.1},
    'medicare': {'current_0_30': 1100, 'total_ar': 1100, 'days_in_ar': 0.0},
}
for payer, deltas in nudge.items():
    m = ar['payer_class'] == payer
    for k, v in deltas.items():
        ar.loc[m, k] = ar.loc[m, k] + v

rev.to_csv(FIN / 'revenue_daily.csv', index=False)
exp.to_csv(FIN / 'expense_daily.csv', index=False)
kpi.to_csv(FIN / 'finance_kpis.csv', index=False)
ar.to_csv(FIN / 'ar_aging.csv', index=False)

# --- MTD through Sep 28 (full days only) ---
mtd_days = 28
kpi_mtd = kpi[(kpi['date'] >= '2026-09-01') & (kpi['date'] <= '2026-09-28') & (kpi['is_partial_day'] == 0)]
mtd_net = float(kpi_mtd['net_revenue'].sum())
mtd_exp = float(kpi_mtd['total_expense'].sum())
mtd_ot = float(kpi_mtd['ot_dollars'].sum())
mtd_cash = float(kpi_mtd['cash_collections'].sum())
mtd_board_imp = float(kpi_mtd['boarding_contribution_impact'].sum())
mtd_lwbs = int(kpi_mtd['lwbs_count'].sum())
mtd_lwbs_imp = float(kpi_mtd['lwbs_estimated_lost_contribution'].sum())
rev_mtd = rev[(rev['date'] >= '2026-09-01') & (rev['date'] <= '2026-09-28') & (rev['is_partial_day'] == 0)]
exp_mtd = exp[(exp['date'] >= '2026-09-01') & (exp['date'] <= '2026-09-28') & (exp['is_partial_day'] == 0)]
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

ph28 = exp[(exp['date'] == '2026-09-28') & (exp['category'] == 'pharmacy')].groupby('cost_center_id')['amount'].sum().sort_values(ascending=False)

s28_staff = staff[staff['shift_date'] == date(2026, 9, 28)]
shorts28 = s28_staff[s28_staff['actual_rn'] < s28_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
s29_staff = staff[staff['shift_date'] == date(2026, 9, 29)]
shorts29 = s29_staff[s29_staff['actual_rn'] < s29_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
night_shorts28 = night28[night28['actual_rn'] < night28['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
tech_shorts28 = s28_staff[s28_staff['actual_tech'] < s28_staff['budgeted_tech']][['shift', 'unit', 'budgeted_tech', 'actual_tech', 'hours_overtime', 'sick_calls']].to_dict('records')
tech_shorts29 = s29_staff[s29_staff['actual_tech'] < s29_staff['budgeted_tech']][['shift', 'unit', 'budgeted_tech', 'actual_tech', 'hours_overtime', 'sick_calls']].to_dict('records')

# medications / DOT
med28 = med[med['date'] == '2026-09-28']
med29 = med[med['date'] == '2026-09-29']
sur_dot_28 = int(med28[med28['ward_id'] == 'W-SUR']['antibiotic_dot'].iloc[0]) if len(med28[med28['ward_id'] == 'W-SUR']) else None
sur_dot_29 = int(med29[med29['ward_id'] == 'W-SUR']['antibiotic_dot'].iloc[0]) if len(med29[med29['ward_id'] == 'W-SUR']) else None
sur_dot_21 = int(med[(med['date'] == tmpl_str) & (med['ward_id'] == 'W-SUR')]['antibiotic_dot'].iloc[0]) if len(med[(med['date'] == tmpl_str) & (med['ward_id'] == 'W-SUR')]) else None
stockouts_28 = med28[med28['stockout_flags'].notna()][['ward_id', 'stockout_flags']].to_dict('records')
stockouts_29 = med29[med29['stockout_flags'].notna()][['ward_id', 'stockout_flags']].to_dict('records')
cs_28 = med28[med28['controlled_substance_variance_count'] > 0][['ward_id', 'controlled_substance_variance_count']].to_dict('records')
cs_29 = med29[med29['controlled_substance_variance_count'] > 0][['ward_id', 'controlled_substance_variance_count']].to_dict('records')

# prior KPI for narrative (Sun 27 Sep + template Mon 21)
kpi27 = kpi[kpi['date'] == '2026-09-27'].iloc[0]
kpi21 = kpi[kpi['date'] == tmpl_str].iloc[0]

# Load ops brief summary for ops_note
ops_path = OUT / '_ops_brief_summary_2026-09-29.json'
ops = json.loads(ops_path.read_text()) if ops_path.exists() else {}

summary = {
    'net28': net28, 'exp28': exp28_tot, 'margin28': round(margin28, 1),
    'ot28': ot28_tot, 'cash28': cash28, 'labor_pct28': round(labor_pct, 2), 'den28': den28,
    'board_hrs_28': bh28_kpi, 'board_imp_28': bh28_kpi * BOARD_RATE, 'lwbs_28': lwbs28,
    'net29': net29, 'exp29': exp29_tot, 'ot29': ot29_tot,
    'board_hrs_29': bh_snap, 'board_imp_29': bh_snap * BOARD_RATE, 'lwbs_29': lwbs29,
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
    'ot28_by_cc': {k: round(v, 2) for k, v in sorted(ot28.items(), key=lambda x: -x[1])},
    'ot29_by_cc': {k: round(v, 2) for k, v in sorted(ot29.items(), key=lambda x: -x[1])},
    'ph28': {k: float(v) for k, v in ph28.items()},
    'ar': ar.to_dict(orient='records'),
    'agency28': float(exp[(exp['date'] == '2026-09-28') & (exp['category'] == 'agency')]['amount'].sum()),
    'shorts28': shorts28, 'shorts29': shorts29, 'night_shorts28': night_shorts28,
    'tech_shorts28': tech_shorts28, 'tech_shorts29': tech_shorts29,
    'scale28': scale28,
    'arr21': arr21, 'arr28': arr28, 'pre29': pre29, 'morning_frac': morning_frac,
    'tmpl_str': tmpl_str,
    'bh28_choice': '100.0h — continuation from Sep 27 KPI 100.0h; ops still ~10 boarders / 41.2h residual overnight into Tuesday',
    'net27_ref': float(kpi27['net_revenue']),
    'margin27_ref': float(kpi27['operating_margin_pct']),
    'ot27_ref': float(kpi27['ot_dollars']),
    'cash27_ref': float(kpi27['cash_collections']),
    'net21_ref': float(kpi21['net_revenue']),
    'margin21_ref': float(kpi21['operating_margin_pct']),
    'opd_visits_28': opd_visits_28,
    'opd_visits_29_part': opd_visits_29_part,
    'sur_dot_28': sur_dot_28, 'sur_dot_29': sur_dot_29, 'sur_dot_21': sur_dot_21,
    'stockouts_28': stockouts_28, 'stockouts_29': stockouts_29,
    'cs_28': cs_28, 'cs_29': cs_29,
    'ops_note': {
        'snapshot': ops.get('snapshot', '2026-09-29T07:00:00-05:00'),
        'boarders': n_board,
        'board_hrs_snap': bh_snap,
        'board_imp_snap': bh_snap * BOARD_RATE,
        'longest_boarding_h': ops.get('longest_boarding_h', 8.0),
        'median_boarding_h': ops.get('median_boarding_h', 3.6),
        'occ_pct': ops.get('occupancy_pct', 85.4),
        'er_dtp_min': ops.get('er_dtp_min', 40.0),
        'allocations': ops.get('allocations', {'approved': 4, 'proposed': 4, 'alert_no_bed': 2, 'overridden': 0}),
        'day_rn_gaps': ['Casualty -1', 'Orthopedics -1', 'OPD Medicine -1'],
        'day_tech_gaps': ['Orthopedics -1'],
        'night_28_gaps': [],
        'clinics_open': True,
        'lwbs_28': lwbs28,
        'lwbs_29_partial': lwbs29,
        'opd_visits_28': opd_visits_28,
        'net28': round(net28, 2), 'exp28': round(exp28_tot, 2), 'margin28': round(margin28, 1),
        'ot28': round(ot28_tot, 2), 'cash28': round(cash28, 2),
        'mtd_margin': round(100.0 * (mtd_net - mtd_exp) / mtd_net, 1) if mtd_net else 0,
        'mtd_net': round(mtd_net, 2), 'mtd_exp': round(mtd_exp, 2),
    },
}

(FIN / '_brief_summary.json').write_text(json.dumps(summary, indent=2, default=float))

(FIN / 'SNAPSHOT_SYNC.md').write_text(f"""# Finance SNAPSHOT sync

**Ops SNAPSHOT:** `2026-09-29T07:00:00-05:00` America/Chicago  
**Finance advanced (this refresh):**
- **2026-09-28** closed as **full day** (`is_partial_day=0`) — was morning-only stub.
- **2026-09-29** morning **partial** through 07:00 (`is_partial_day=1`).
- **AR aging** `snapshot_date` → **2026-09-29**.
- Charts under `finance/charts/` refreshed.

**Method:** {tmpl_str} Monday revenue/expense template scaled to Mon 28 Sep ER+Casualty+OPD wait arrivals ({arr28} ≈ {arr21} on {tmpl_date.day} Sep × {scale28:.4f}); OT from staffing hours × **${OT_RATE:.0f}**. Closed Sep 28 boarding hours set to **{bh28_kpi}h** (continuation from Sep 27 KPI 100.0h; ops still ~10 boarders / 41.2h residual). Boarding contribution = boarded-hours × **EXAMPLE ${BOARD_RATE:.0f}**; LWBS × **EXAMPLE ${LWBS_RATE:.0f}** (encounters LWBS=**{lwbs28}** on 28 Sep). Tuesday partial scales closed Mon by pre-07 arrival share ({pre29}/{arr28}). Synthetic / de-identified only.

**Last full financial day for CFO briefs:** **28 Sep 2026**. Sep 29 partial is not annualizable. Clinics **OPEN** Tuesday — Monday was also OPEN (OPD {opd_visits_28} visits); residual boarders still hold EXAMPLE contribution at risk.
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
print(f'Sep28 net ${net28:,.0f} exp ${exp28_tot:,.0f} margin {margin28:.1f}% OT ${ot28_tot:,.0f} cash ${cash28:,.0f}')
print(f'Sep29 partial net ${net29:,.0f} exp ${exp29_tot:,.0f} OT ${ot29_tot:,.0f}')
print(f'MTD net ${mtd_net:,.0f} vs bud ${mtd_bud_net:,.0f} ({100*(mtd_net/mtd_bud_net-1):+.1f}%)')
print(f'MTD exp ${mtd_exp:,.0f} vs bud ${mtd_bud_exp:,.0f} ({100*(mtd_exp/mtd_bud_exp-1):+.1f}%)')
print(f'MTD margin {100*(mtd_net-mtd_exp)/mtd_net:.1f}%')
print(f'Board snap {n_board} / {bh_snap:.1f}h → ${bh_snap*BOARD_RATE:,.0f}')
print(f'Top gaps: {top_gaps}')
print('den28', den28, 'mtd_den', mtd_den)
print('kpi flags', kpi[kpi.date.isin(['2026-09-28','2026-09-29'])][['date','is_partial_day','net_revenue','ot_dollars','boarding_hours','lwbs_count']].to_string())
print('ph28 top', dict(list(ph28.head(6).items())))
print('sur_dot', sur_dot_28, sur_dot_29, 'vs21', sur_dot_21)
print('ot28_by_cc', dict(sorted(ot28.items(), key=lambda x: -x[1])))
print('ot29_by_cc', dict(sorted(ot29.items(), key=lambda x: -x[1])))
print('shorts28', shorts28)
print('shorts29', shorts29)
print('tech_shorts29', tech_shorts29)
print('DONE')
