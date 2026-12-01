"""Advance finance SNAPSHOT to 2026-09-30 07:00: close Sep 29 full, add Sep 30 partial."""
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
SNAP = datetime(2026, 9, 30, 7, 0, tzinfo=TZ)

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


# --- volumes: Sep 22 Tuesday template for Sep 29 Tuesday ---
arr22 = day_arrivals_eco(date(2026, 9, 22))
tmpl_date = date(2026, 9, 22)
tmpl_str = '2026-09-22'
if arr22 == 0 or tmpl_str not in set(rev['date']):
    arr22 = day_arrivals_eco(date(2026, 9, 15))
    tmpl_date = date(2026, 9, 15)
    tmpl_str = '2026-09-15'
    print(f'Fallback to Sep 15 Tuesday template; arrivals={arr22}')

arr28 = day_arrivals_eco(date(2026, 9, 28))
arr29 = day_arrivals_eco(date(2026, 9, 29))
pre29 = pre07_arrivals(date(2026, 9, 29))
pre30 = pre07_arrivals(date(2026, 9, 30))
scale29 = arr29 / arr22 if arr22 else 1.0
print(f'Template {tmpl_str} arrivals={arr22}, Sep29={arr29}, scale29={scale29:.4f}')
print(f'Sep28 arrivals={arr28}; pre07 Sep29={pre29}, Sep30={pre30}')

# Full-day Sep 29 OT
ot29 = ot_by_cc(date(2026, 9, 29))
# Partial Sep 30 OT: overnight night 29 Sep + day shift 30 Sep known at 07:00
night29 = staff[(staff['shift_date'] == date(2026, 9, 29)) & (staff['shift'] == 'night')]
day30 = staff[(staff['shift_date'] == date(2026, 9, 30)) & (staff['shift'] == 'day')]
ot30 = ot_by_cc_for_rows(pd.concat([night29, day30], ignore_index=True))
print('OT29 full total', round(sum(ot29.values()), 2), ot29)
print('OT30 partial total', round(sum(ot30.values()), 2), ot30)

# Boarding hours closed Sep 29: continue 100.0h (residual still ~10 / 41.2h into Wednesday)
bh29_kpi = 100.0
n_board, bh_snap = snap_board_hours()
if abs(bh_snap - 41.2) < 0.05:
    bh_snap = 41.2
print('board hrs Sep29 kpi_use', bh29_kpi, 'snap', n_board, round(bh_snap, 1))

# LWBS
s29 = pd.Timestamp(datetime(2026, 9, 29, 0, 0, tzinfo=TZ))
e30 = pd.Timestamp(datetime(2026, 9, 30, 0, 0, tzinfo=TZ))
e30_0700 = pd.Timestamp(SNAP)
day29_enc = enc[(enc['arrival_ts'] >= s29) & (enc['arrival_ts'] < e30)]
lwbs29 = int((day29_enc['current_status'] == 'left_without_being_seen').sum())
part30_enc = enc[(enc['arrival_ts'] >= e30) & (enc['arrival_ts'] < e30_0700)]
lwbs30 = int((part30_enc['current_status'] == 'left_without_being_seen').sum())
print('lwbs29', lwbs29, 'lwbs30', lwbs30)

opd_visits_29 = int((day29_enc['encounter_type'] == 'opd_visit').sum())
opd_visits_30_part = int((part30_enc['encounter_type'] == 'opd_visit').sum())

# --- remove Sep 29 partial stub ---
rev = rev[rev['date'] != '2026-09-29'].copy()
exp = exp[exp['date'] != '2026-09-29'].copy()
kpi = kpi[kpi['date'] != '2026-09-29'].copy()

# --- build Sep 29 full from Tuesday template ---
rev_t = rev[rev['date'] == tmpl_str].copy()
exp_t = exp[exp['date'] == tmpl_str].copy()

money_cols = ['gross_charges', 'contractual_adjustments', 'charity_care', 'denials', 'net_revenue', 'cash_collections']
rev29 = rev_t.copy()
rev29['date'] = '2026-09-29'
rev29['is_partial_day'] = 0
for c in money_cols:
    rev29[c] = (rev29[c] * scale29).round(2)
rev29['encounter_count'] = (rev29['encounter_count'] * scale29).round().astype(int)

exp29 = exp_t.copy()
exp29['date'] = '2026-09-29'
exp29['is_partial_day'] = 0
exp29['amount'] = (exp29['amount'] * scale29).round(2)
if 'hours_if_labor' in exp29.columns:
    exp29['hours_if_labor'] = exp29['hours_if_labor'] * scale29

# replace ot_premium with staffing-based; agency $0
exp29 = exp29[exp29['category'] != 'ot_premium'].copy()
exp29.loc[exp29['category'] == 'agency', 'amount'] = 0.0
ot_rows = []
for cc, amt in sorted(ot29.items()):
    if amt <= 0:
        continue
    ot_rows.append({
        'date': '2026-09-29', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 0,
    })
exp29 = pd.concat([exp29, pd.DataFrame(ot_rows)], ignore_index=True)

net29 = float(rev29['net_revenue'].sum())
exp29_tot = float(exp29['amount'].sum())
ot29_tot = float(sum(ot29.values()))
cash29 = float(rev29['cash_collections'].sum())
den29 = float(rev29['denials'].sum())
labor_rn_tech = float(exp29[exp29['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct = 100.0 * labor_rn_tech / net29 if net29 else 0
margin29 = 100.0 * (net29 - exp29_tot) / net29 if net29 else 0
kpi29 = {
    'date': '2026-09-29', 'is_partial_day': 0,
    'net_revenue': round(net29, 2), 'total_expense': round(exp29_tot, 2),
    'operating_margin_pct': round(margin29, 1),
    'labor_as_pct_of_nps': round(labor_pct, 2),
    'ot_dollars': round(ot29_tot, 2),
    'boarding_hours': round(bh29_kpi, 1),
    'boarding_contribution_impact': round(bh29_kpi * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs29,
    'lwbs_estimated_lost_contribution': round(lwbs29 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash29, 2),
}

# --- Sep 30 partial: scale closed Sep 29 by pre-07 share of closed day volumes ---
morning_frac = pre30 / arr29 if arr29 else 0.0
print('morning_frac', morning_frac)

rev30 = rev29.copy()
rev30['date'] = '2026-09-30'
rev30['is_partial_day'] = 1
for c in money_cols:
    rev30[c] = (rev30[c] * morning_frac).round(2)
rev30['encounter_count'] = (rev30['encounter_count'] * morning_frac).round().astype(int)

exp30 = exp29.copy()
exp30['date'] = '2026-09-30'
exp30['is_partial_day'] = 1
exp30['amount'] = (exp30['amount'] * morning_frac).round(2)
if 'hours_if_labor' in exp30.columns:
    exp30['hours_if_labor'] = exp30['hours_if_labor'] * morning_frac
exp30 = exp30[exp30['category'] != 'ot_premium'].copy()
ot30_rows = []
for cc, amt in sorted(ot30.items()):
    if amt <= 0:
        continue
    ot30_rows.append({
        'date': '2026-09-30', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 1,
    })
exp30 = pd.concat([exp30, pd.DataFrame(ot30_rows)], ignore_index=True)

net30 = float(rev30['net_revenue'].sum())
exp30_tot = float(exp30['amount'].sum())
ot30_tot = float(sum(ot30.values()))
cash30 = float(rev30['cash_collections'].sum())
labor30 = float(exp30[exp30['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct30 = 100.0 * labor30 / net30 if net30 else 0
margin30 = 100.0 * (net30 - exp30_tot) / net30 if net30 else 0
kpi30 = {
    'date': '2026-09-30', 'is_partial_day': 1,
    'net_revenue': round(net30, 2), 'total_expense': round(exp30_tot, 2),
    'operating_margin_pct': round(margin30, 1),
    'labor_as_pct_of_nps': round(labor_pct30, 2),
    'ot_dollars': round(ot30_tot, 2),
    'boarding_hours': round(bh_snap, 1),
    'boarding_contribution_impact': round(bh_snap * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs30,
    'lwbs_estimated_lost_contribution': round(lwbs30 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash30, 2),
}

rev = pd.concat([rev, rev29, rev30], ignore_index=True)
exp = pd.concat([exp, exp29, exp30], ignore_index=True)
kpi = pd.concat([kpi, pd.DataFrame([kpi29, kpi30])], ignore_index=True)

# AR aging → 2026-09-30 (small synthetic drift)
ar = ar.copy()
ar['snapshot_date'] = '2026-09-30'
nudge = {
    'medicaid': {'d61_90': 1500, 'total_ar': 1500, 'days_in_ar': 0.1},
    'self_pay': {'d90_plus': 800, 'total_ar': 800, 'days_in_ar': 0.1},
    'commercial': {'current_0_30': 2500, 'total_ar': 2500, 'days_in_ar': -0.1},
    'medicare': {'current_0_30': 1200, 'total_ar': 1200, 'days_in_ar': 0.0},
}
for payer, deltas in nudge.items():
    m = ar['payer_class'] == payer
    for k, v in deltas.items():
        ar.loc[m, k] = ar.loc[m, k] + v

rev.to_csv(FIN / 'revenue_daily.csv', index=False)
exp.to_csv(FIN / 'expense_daily.csv', index=False)
kpi.to_csv(FIN / 'finance_kpis.csv', index=False)
ar.to_csv(FIN / 'ar_aging.csv', index=False)

# --- MTD through Sep 29 (full days only) ---
mtd_days = 29
kpi_mtd = kpi[(kpi['date'] >= '2026-09-01') & (kpi['date'] <= '2026-09-29') & (kpi['is_partial_day'] == 0)]
mtd_net = float(kpi_mtd['net_revenue'].sum())
mtd_exp = float(kpi_mtd['total_expense'].sum())
mtd_ot = float(kpi_mtd['ot_dollars'].sum())
mtd_cash = float(kpi_mtd['cash_collections'].sum())
mtd_board_imp = float(kpi_mtd['boarding_contribution_impact'].sum())
mtd_lwbs = int(kpi_mtd['lwbs_count'].sum())
mtd_lwbs_imp = float(kpi_mtd['lwbs_estimated_lost_contribution'].sum())
rev_mtd = rev[(rev['date'] >= '2026-09-01') & (rev['date'] <= '2026-09-29') & (rev['is_partial_day'] == 0)]
exp_mtd = exp[(exp['date'] >= '2026-09-01') & (exp['date'] <= '2026-09-29') & (exp['is_partial_day'] == 0)]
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

ph29 = exp[(exp['date'] == '2026-09-29') & (exp['category'] == 'pharmacy')].groupby('cost_center_id')['amount'].sum().sort_values(ascending=False)

s29_staff = staff[staff['shift_date'] == date(2026, 9, 29)]
shorts29 = s29_staff[s29_staff['actual_rn'] < s29_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
s30_staff = staff[staff['shift_date'] == date(2026, 9, 30)]
shorts30 = s30_staff[s30_staff['actual_rn'] < s30_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
night_shorts29 = night29[night29['actual_rn'] < night29['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
tech_shorts29 = s29_staff[s29_staff['actual_tech'] < s29_staff['budgeted_tech']][['shift', 'unit', 'budgeted_tech', 'actual_tech', 'hours_overtime', 'sick_calls']].to_dict('records')
tech_shorts30 = s30_staff[s30_staff['actual_tech'] < s30_staff['budgeted_tech']][['shift', 'unit', 'budgeted_tech', 'actual_tech', 'hours_overtime', 'sick_calls']].to_dict('records')

# medications / DOT
med29 = med[med['date'] == '2026-09-29']
med30 = med[med['date'] == '2026-09-30']
sur_dot_29 = int(med29[med29['ward_id'] == 'W-SUR']['antibiotic_dot'].iloc[0]) if len(med29[med29['ward_id'] == 'W-SUR']) else None
sur_dot_30 = int(med30[med30['ward_id'] == 'W-SUR']['antibiotic_dot'].iloc[0]) if len(med30[med30['ward_id'] == 'W-SUR']) else None
sur_dot_22 = int(med[(med['date'] == tmpl_str) & (med['ward_id'] == 'W-SUR')]['antibiotic_dot'].iloc[0]) if len(med[(med['date'] == tmpl_str) & (med['ward_id'] == 'W-SUR')]) else None
stockouts_29 = med29[med29['stockout_flags'].notna()][['ward_id', 'stockout_flags']].to_dict('records')
stockouts_30 = med30[med30['stockout_flags'].notna()][['ward_id', 'stockout_flags']].to_dict('records')
cs_29 = med29[med29['controlled_substance_variance_count'] > 0][['ward_id', 'controlled_substance_variance_count']].to_dict('records')
cs_30 = med30[med30['controlled_substance_variance_count'] > 0][['ward_id', 'controlled_substance_variance_count']].to_dict('records')

# prior KPI for narrative (Mon 28 Sep + template Tue 22)
kpi28 = kpi[kpi['date'] == '2026-09-28'].iloc[0]
kpi22 = kpi[kpi['date'] == tmpl_str].iloc[0]

# Load ops brief summary for ops_note
ops_path = OUT / '_ops_brief_summary_2026-09-30.json'
ops = json.loads(ops_path.read_text()) if ops_path.exists() else {}

summary = {
    'net29': net29, 'exp29': exp29_tot, 'margin29': round(margin29, 1),
    'ot29': ot29_tot, 'cash29': cash29, 'labor_pct29': round(labor_pct, 2), 'den29': den29,
    'board_hrs_29': bh29_kpi, 'board_imp_29': bh29_kpi * BOARD_RATE, 'lwbs_29': lwbs29,
    'net30': net30, 'exp30': exp30_tot, 'ot30': ot30_tot,
    'board_hrs_30': bh_snap, 'board_imp_30': bh_snap * BOARD_RATE, 'lwbs_30': lwbs30,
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
    'ot29_by_cc': {k: round(v, 2) for k, v in sorted(ot29.items(), key=lambda x: -x[1])},
    'ot30_by_cc': {k: round(v, 2) for k, v in sorted(ot30.items(), key=lambda x: -x[1])},
    'ph29': {k: float(v) for k, v in ph29.items()},
    'ar': ar.to_dict(orient='records'),
    'agency29': float(exp[(exp['date'] == '2026-09-29') & (exp['category'] == 'agency')]['amount'].sum()),
    'shorts29': shorts29, 'shorts30': shorts30, 'night_shorts29': night_shorts29,
    'tech_shorts29': tech_shorts29, 'tech_shorts30': tech_shorts30,
    'scale29': scale29,
    'arr22': arr22, 'arr29': arr29, 'pre30': pre30, 'morning_frac': morning_frac,
    'tmpl_str': tmpl_str,
    'bh29_choice': '100.0h — continuation from Sep 28 KPI 100.0h; ops still ~10 boarders / 41.2h residual overnight into Wednesday',
    'net28_ref': float(kpi28['net_revenue']),
    'margin28_ref': float(kpi28['operating_margin_pct']),
    'ot28_ref': float(kpi28['ot_dollars']),
    'cash28_ref': float(kpi28['cash_collections']),
    'net22_ref': float(kpi22['net_revenue']),
    'margin22_ref': float(kpi22['operating_margin_pct']),
    'opd_visits_29': opd_visits_29,
    'opd_visits_30_part': opd_visits_30_part,
    'sur_dot_29': sur_dot_29, 'sur_dot_30': sur_dot_30, 'sur_dot_22': sur_dot_22,
    'stockouts_29': stockouts_29, 'stockouts_30': stockouts_30,
    'cs_29': cs_29, 'cs_30': cs_30,
    'ops_note': {
        'snapshot': ops.get('snapshot', '2026-09-30T07:00:00-05:00'),
        'boarders': n_board,
        'board_hrs_snap': bh_snap,
        'board_imp_snap': bh_snap * BOARD_RATE,
        'longest_boarding_h': ops.get('longest_boarding_h', 8.0),
        'median_boarding_h': ops.get('median_boarding_h', 3.6),
        'occ_pct': ops.get('occupancy_pct', 85.4),
        'er_dtp_min': ops.get('er_dtp_min', 40.0),
        'allocations': ops.get('allocations', {'approved': 4, 'proposed': 4, 'alert_no_bed': 2, 'overridden': 0}),
        'day_rn_gaps': ['OPD Medicine -1'],
        'day_tech_gaps': [],
        'night_29_gaps': ['Orthopedics -1'],
        'clinics_open': True,
        'lwbs_29': lwbs29,
        'lwbs_30_partial': lwbs30,
        'opd_visits_29': opd_visits_29,
        'net29': round(net29, 2), 'exp29': round(exp29_tot, 2), 'margin29': round(margin29, 1),
        'ot29': round(ot29_tot, 2), 'cash29': round(cash29, 2),
        'mtd_margin': round(100.0 * (mtd_net - mtd_exp) / mtd_net, 1) if mtd_net else 0,
        'mtd_net': round(mtd_net, 2), 'mtd_exp': round(mtd_exp, 2),
    },
}

(FIN / '_brief_summary.json').write_text(json.dumps(summary, indent=2, default=float))

(FIN / 'SNAPSHOT_SYNC.md').write_text(f"""# Finance SNAPSHOT sync

**Ops SNAPSHOT:** `2026-09-30T07:00:00-05:00` America/Chicago  
**Finance advanced (this refresh):**
- **2026-09-29** closed as **full day** (`is_partial_day=0`) — was morning-only stub.
- **2026-09-30** morning **partial** through 07:00 (`is_partial_day=1`).
- **AR aging** `snapshot_date` → **2026-09-30**.
- Charts under `finance/charts/` refreshed.

**Method:** {tmpl_str} Tuesday revenue/expense template scaled to Tue 29 Sep ER+Casualty+OPD wait arrivals ({arr29} ≈ {arr22} on {tmpl_date.day} Sep × {scale29:.4f}); OT from staffing hours × **${OT_RATE:.0f}**. Closed Sep 29 boarding hours set to **{bh29_kpi}h** (continuation from Sep 28 KPI 100.0h; ops still ~10 boarders / 41.2h residual). Boarding contribution = boarded-hours × **EXAMPLE ${BOARD_RATE:.0f}**; LWBS × **EXAMPLE ${LWBS_RATE:.0f}** (encounters LWBS=**{lwbs29}** on 29 Sep). Wednesday partial scales closed Tue by pre-07 arrival share ({pre30}/{arr29}). Synthetic / de-identified only.

**Last full financial day for CFO briefs:** **29 Sep 2026**. Sep 30 partial is not annualizable. Clinics **OPEN** Wednesday — Tuesday was also OPEN (OPD {opd_visits_29} visits); residual boarders still hold EXAMPLE contribution at risk.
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
print(f'Sep29 net ${net29:,.0f} exp ${exp29_tot:,.0f} margin {margin29:.1f}% OT ${ot29_tot:,.0f} cash ${cash29:,.0f}')
print(f'Sep30 partial net ${net30:,.0f} exp ${exp30_tot:,.0f} OT ${ot30_tot:,.0f}')
print(f'MTD net ${mtd_net:,.0f} vs bud ${mtd_bud_net:,.0f} ({100*(mtd_net/mtd_bud_net-1):+.1f}%)')
print(f'MTD exp ${mtd_exp:,.0f} vs bud ${mtd_bud_exp:,.0f} ({100*(mtd_exp/mtd_bud_exp-1):+.1f}%)')
print(f'MTD margin {100*(mtd_net-mtd_exp)/mtd_net:.1f}%')
print(f'Board snap {n_board} / {bh_snap:.1f}h → ${bh_snap*BOARD_RATE:,.0f}')
print(f'Top gaps: {top_gaps}')
print('den29', den29, 'mtd_den', mtd_den)
print('kpi flags', kpi[kpi.date.isin(['2026-09-29','2026-09-30'])][['date','is_partial_day','net_revenue','ot_dollars','boarding_hours','lwbs_count']].to_string())
print('ph29 top', dict(list(ph29.head(6).items())))
print('sur_dot', sur_dot_29, sur_dot_30, 'vs22', sur_dot_22)
print('ot29_by_cc', dict(sorted(ot29.items(), key=lambda x: -x[1])))
print('ot30_by_cc', dict(sorted(ot30.items(), key=lambda x: -x[1])))
print('shorts29', shorts29)
print('shorts30', shorts30)
print('night_shorts29', night_shorts29)
print('tech_shorts30', tech_shorts30)
print('DONE')
