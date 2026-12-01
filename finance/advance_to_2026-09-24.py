"""Advance finance SNAPSHOT to 2026-09-24 07:00: close Sep 23 full, add Sep 24 partial."""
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
SNAP = datetime(2026, 9, 24, 7, 0, tzinfo=TZ)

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


# --- volumes: Sep 16 Wednesday template for Sep 23 Wednesday ---
arr16 = day_arrivals_eco(date(2026, 9, 16))
tmpl_date = date(2026, 9, 16)
tmpl_str = '2026-09-16'
if arr16 == 0 or tmpl_str not in set(rev['date']):
    arr16 = day_arrivals_eco(date(2026, 9, 9))
    tmpl_date = date(2026, 9, 9)
    tmpl_str = '2026-09-09'
    print(f'Fallback to Sep 9 Wednesday template; arrivals={arr16}')

arr22 = day_arrivals_eco(date(2026, 9, 22))
arr23 = day_arrivals_eco(date(2026, 9, 23))
pre23 = pre07_arrivals(date(2026, 9, 23))
pre24 = pre07_arrivals(date(2026, 9, 24))
scale23 = arr23 / arr16 if arr16 else 1.0
print(f'Template {tmpl_str} arrivals={arr16}, Sep23={arr23}, scale23={scale23:.4f}')
print(f'Sep22 arrivals={arr22}; pre07 Sep23={pre23}, Sep24={pre24}')

# Full-day Sep 23 OT
ot23 = ot_by_cc(date(2026, 9, 23))
# Partial Sep 24 OT: overnight night 23 Sep + day shift 24 Sep known at 07:00
night23 = staff[(staff['shift_date'] == date(2026, 9, 23)) & (staff['shift'] == 'night')]
day24 = staff[(staff['shift_date'] == date(2026, 9, 24)) & (staff['shift'] == 'day')]
ot24 = ot_by_cc_for_rows(pd.concat([night23, day24], ignore_index=True))
print('OT23 full total', round(sum(ot23.values()), 2), ot23)
print('OT24 partial total', round(sum(ot24.values()), 2), ot24)

# Boarding hours closed Sep 23: continue 100.0h (residual still ~10 / 41.2h into Thursday)
bh23_kpi = 100.0
n_board, bh_snap = snap_board_hours()
if abs(bh_snap - 41.2) < 0.05:
    bh_snap = 41.2
print('board hrs Sep23 kpi_use', bh23_kpi, 'snap', n_board, round(bh_snap, 1))

# LWBS
s23 = pd.Timestamp(datetime(2026, 9, 23, 0, 0, tzinfo=TZ))
e24 = pd.Timestamp(datetime(2026, 9, 24, 0, 0, tzinfo=TZ))
e24_0700 = pd.Timestamp(SNAP)
day23_enc = enc[(enc['arrival_ts'] >= s23) & (enc['arrival_ts'] < e24)]
lwbs23 = int((day23_enc['current_status'] == 'left_without_being_seen').sum())
part24_enc = enc[(enc['arrival_ts'] >= e24) & (enc['arrival_ts'] < e24_0700)]
lwbs24 = int((part24_enc['current_status'] == 'left_without_being_seen').sum())
print('lwbs23', lwbs23, 'lwbs24', lwbs24)

opd_visits_23 = int((day23_enc['encounter_type'] == 'opd_visit').sum())
opd_visits_24_part = int((part24_enc['encounter_type'] == 'opd_visit').sum())

# --- remove Sep 23 partial stub ---
rev = rev[rev['date'] != '2026-09-23'].copy()
exp = exp[exp['date'] != '2026-09-23'].copy()
kpi = kpi[kpi['date'] != '2026-09-23'].copy()

# --- build Sep 23 full from Wednesday template ---
rev_t = rev[rev['date'] == tmpl_str].copy()
exp_t = exp[exp['date'] == tmpl_str].copy()

money_cols = ['gross_charges', 'contractual_adjustments', 'charity_care', 'denials', 'net_revenue', 'cash_collections']
rev23 = rev_t.copy()
rev23['date'] = '2026-09-23'
rev23['is_partial_day'] = 0
for c in money_cols:
    rev23[c] = (rev23[c] * scale23).round(2)
rev23['encounter_count'] = (rev23['encounter_count'] * scale23).round().astype(int)

exp23 = exp_t.copy()
exp23['date'] = '2026-09-23'
exp23['is_partial_day'] = 0
exp23['amount'] = (exp23['amount'] * scale23).round(2)
if 'hours_if_labor' in exp23.columns:
    exp23['hours_if_labor'] = exp23['hours_if_labor'] * scale23

# replace ot_premium with staffing-based; agency $0
exp23 = exp23[exp23['category'] != 'ot_premium'].copy()
exp23.loc[exp23['category'] == 'agency', 'amount'] = 0.0
ot_rows = []
for cc, amt in sorted(ot23.items()):
    if amt <= 0:
        continue
    ot_rows.append({
        'date': '2026-09-23', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 0,
    })
exp23 = pd.concat([exp23, pd.DataFrame(ot_rows)], ignore_index=True)

net23 = float(rev23['net_revenue'].sum())
exp23_tot = float(exp23['amount'].sum())
ot23_tot = float(sum(ot23.values()))
cash23 = float(rev23['cash_collections'].sum())
den23 = float(rev23['denials'].sum())
labor_rn_tech = float(exp23[exp23['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct = 100.0 * labor_rn_tech / net23 if net23 else 0
margin23 = 100.0 * (net23 - exp23_tot) / net23 if net23 else 0
kpi23 = {
    'date': '2026-09-23', 'is_partial_day': 0,
    'net_revenue': round(net23, 2), 'total_expense': round(exp23_tot, 2),
    'operating_margin_pct': round(margin23, 1),
    'labor_as_pct_of_nps': round(labor_pct, 2),
    'ot_dollars': round(ot23_tot, 2),
    'boarding_hours': round(bh23_kpi, 1),
    'boarding_contribution_impact': round(bh23_kpi * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs23,
    'lwbs_estimated_lost_contribution': round(lwbs23 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash23, 2),
}

# --- Sep 24 partial: scale closed Sep 23 by pre-07 share of closed day volumes ---
morning_frac = pre24 / arr23 if arr23 else 0.0
print('morning_frac', morning_frac)

rev24 = rev23.copy()
rev24['date'] = '2026-09-24'
rev24['is_partial_day'] = 1
for c in money_cols:
    rev24[c] = (rev24[c] * morning_frac).round(2)
rev24['encounter_count'] = (rev24['encounter_count'] * morning_frac).round().astype(int)

exp24 = exp23.copy()
exp24['date'] = '2026-09-24'
exp24['is_partial_day'] = 1
exp24['amount'] = (exp24['amount'] * morning_frac).round(2)
if 'hours_if_labor' in exp24.columns:
    exp24['hours_if_labor'] = exp24['hours_if_labor'] * morning_frac
exp24 = exp24[exp24['category'] != 'ot_premium'].copy()
ot24_rows = []
for cc, amt in sorted(ot24.items()):
    if amt <= 0:
        continue
    ot24_rows.append({
        'date': '2026-09-24', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 1,
    })
exp24 = pd.concat([exp24, pd.DataFrame(ot24_rows)], ignore_index=True)

net24 = float(rev24['net_revenue'].sum())
exp24_tot = float(exp24['amount'].sum())
ot24_tot = float(sum(ot24.values()))
cash24 = float(rev24['cash_collections'].sum())
labor24 = float(exp24[exp24['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct24 = 100.0 * labor24 / net24 if net24 else 0
margin24 = 100.0 * (net24 - exp24_tot) / net24 if net24 else 0
kpi24 = {
    'date': '2026-09-24', 'is_partial_day': 1,
    'net_revenue': round(net24, 2), 'total_expense': round(exp24_tot, 2),
    'operating_margin_pct': round(margin24, 1),
    'labor_as_pct_of_nps': round(labor_pct24, 2),
    'ot_dollars': round(ot24_tot, 2),
    'boarding_hours': round(bh_snap, 1),
    'boarding_contribution_impact': round(bh_snap * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs24,
    'lwbs_estimated_lost_contribution': round(lwbs24 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash24, 2),
}

rev = pd.concat([rev, rev23, rev24], ignore_index=True)
exp = pd.concat([exp, exp23, exp24], ignore_index=True)
kpi = pd.concat([kpi, pd.DataFrame([kpi23, kpi24])], ignore_index=True)

# AR aging → 2026-09-24 (small synthetic drift)
ar = ar.copy()
ar['snapshot_date'] = '2026-09-24'
nudge = {
    'medicaid': {'d61_90': 2300, 'total_ar': 2300, 'days_in_ar': 0.1},
    'self_pay': {'d90_plus': 1200, 'total_ar': 1200, 'days_in_ar': 0.1},
    'commercial': {'current_0_30': 4500, 'total_ar': 4500, 'days_in_ar': -0.1},
    'medicare': {'current_0_30': 2100, 'total_ar': 2100, 'days_in_ar': 0.0},
}
for payer, deltas in nudge.items():
    m = ar['payer_class'] == payer
    for k, v in deltas.items():
        ar.loc[m, k] = ar.loc[m, k] + v

rev.to_csv(FIN / 'revenue_daily.csv', index=False)
exp.to_csv(FIN / 'expense_daily.csv', index=False)
kpi.to_csv(FIN / 'finance_kpis.csv', index=False)
ar.to_csv(FIN / 'ar_aging.csv', index=False)

# --- MTD through Sep 23 (full days only) ---
mtd_days = 23
kpi_mtd = kpi[(kpi['date'] >= '2026-09-01') & (kpi['date'] <= '2026-09-23') & (kpi['is_partial_day'] == 0)]
mtd_net = float(kpi_mtd['net_revenue'].sum())
mtd_exp = float(kpi_mtd['total_expense'].sum())
mtd_ot = float(kpi_mtd['ot_dollars'].sum())
mtd_cash = float(kpi_mtd['cash_collections'].sum())
mtd_board_imp = float(kpi_mtd['boarding_contribution_impact'].sum())
mtd_lwbs = int(kpi_mtd['lwbs_count'].sum())
mtd_lwbs_imp = float(kpi_mtd['lwbs_estimated_lost_contribution'].sum())
rev_mtd = rev[(rev['date'] >= '2026-09-01') & (rev['date'] <= '2026-09-23') & (rev['is_partial_day'] == 0)]
exp_mtd = exp[(exp['date'] >= '2026-09-01') & (exp['date'] <= '2026-09-23') & (exp['is_partial_day'] == 0)]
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

ph23 = exp[(exp['date'] == '2026-09-23') & (exp['category'] == 'pharmacy')].groupby('cost_center_id')['amount'].sum().sort_values(ascending=False)

s23_staff = staff[staff['shift_date'] == date(2026, 9, 23)]
shorts23 = s23_staff[s23_staff['actual_rn'] < s23_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
s24_staff = staff[staff['shift_date'] == date(2026, 9, 24)]
shorts24 = s24_staff[s24_staff['actual_rn'] < s24_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
night_shorts23 = night23[night23['actual_rn'] < night23['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
tech_shorts23 = s23_staff[s23_staff['actual_tech'] < s23_staff['budgeted_tech']][['shift', 'unit', 'budgeted_tech', 'actual_tech', 'hours_overtime', 'sick_calls']].to_dict('records')
tech_shorts24 = s24_staff[s24_staff['actual_tech'] < s24_staff['budgeted_tech']][['shift', 'unit', 'budgeted_tech', 'actual_tech', 'hours_overtime', 'sick_calls']].to_dict('records')

# medications / DOT
med23 = med[med['date'] == '2026-09-23']
med24 = med[med['date'] == '2026-09-24']
sur_dot_23 = int(med23[med23['ward_id'] == 'W-SUR']['antibiotic_dot'].iloc[0]) if len(med23[med23['ward_id'] == 'W-SUR']) else None
sur_dot_24 = int(med24[med24['ward_id'] == 'W-SUR']['antibiotic_dot'].iloc[0]) if len(med24[med24['ward_id'] == 'W-SUR']) else None
sur_dot_16 = int(med[(med['date'] == '2026-09-16') & (med['ward_id'] == 'W-SUR')]['antibiotic_dot'].iloc[0]) if len(med[(med['date'] == '2026-09-16') & (med['ward_id'] == 'W-SUR')]) else None
stockouts_23 = med23[med23['stockout_flags'].notna()][['ward_id', 'stockout_flags']].to_dict('records')
stockouts_24 = med24[med24['stockout_flags'].notna()][['ward_id', 'stockout_flags']].to_dict('records')
cs_23 = med23[med23['controlled_substance_variance_count'] > 0][['ward_id', 'controlled_substance_variance_count']].to_dict('records')
cs_24 = med24[med24['controlled_substance_variance_count'] > 0][['ward_id', 'controlled_substance_variance_count']].to_dict('records')

# prior KPI for narrative (Tue 22 Sep + template Wed 16)
kpi22 = kpi[kpi['date'] == '2026-09-22'].iloc[0]
kpi16 = kpi[kpi['date'] == tmpl_str].iloc[0]

summary = {
    'net23': net23, 'exp23': exp23_tot, 'margin23': round(margin23, 1),
    'ot23': ot23_tot, 'cash23': cash23, 'labor_pct23': round(labor_pct, 2), 'den23': den23,
    'board_hrs_23': bh23_kpi, 'board_imp_23': bh23_kpi * BOARD_RATE, 'lwbs_23': lwbs23,
    'net24': net24, 'exp24': exp24_tot, 'ot24': ot24_tot,
    'board_hrs_24': bh_snap, 'board_imp_24': bh_snap * BOARD_RATE, 'lwbs_24': lwbs24,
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
    'ot23_by_cc': {k: round(v, 2) for k, v in sorted(ot23.items(), key=lambda x: -x[1])},
    'ot24_by_cc': {k: round(v, 2) for k, v in sorted(ot24.items(), key=lambda x: -x[1])},
    'ph23': {k: float(v) for k, v in ph23.items()},
    'ar': ar.to_dict(orient='records'),
    'agency23': float(exp[(exp['date'] == '2026-09-23') & (exp['category'] == 'agency')]['amount'].sum()),
    'shorts23': shorts23, 'shorts24': shorts24, 'night_shorts23': night_shorts23,
    'tech_shorts23': tech_shorts23, 'tech_shorts24': tech_shorts24,
    'scale23': scale23,
    'arr16': arr16, 'arr23': arr23, 'pre24': pre24, 'morning_frac': morning_frac,
    'tmpl_str': tmpl_str,
    'bh23_choice': '100.0h — continuation from Sep 22 KPI 100.0h; ops still ~10 boarders / 41.2h residual overnight into Thursday',
    'net22_ref': float(kpi22['net_revenue']),
    'margin22_ref': float(kpi22['operating_margin_pct']),
    'ot22_ref': float(kpi22['ot_dollars']),
    'cash22_ref': float(kpi22['cash_collections']),
    'net16_ref': float(kpi16['net_revenue']),
    'margin16_ref': float(kpi16['operating_margin_pct']),
    'opd_visits_23': opd_visits_23,
    'opd_visits_24_part': opd_visits_24_part,
    'sur_dot_23': sur_dot_23, 'sur_dot_24': sur_dot_24, 'sur_dot_16': sur_dot_16,
    'stockouts_23': stockouts_23, 'stockouts_24': stockouts_24,
    'cs_23': cs_23, 'cs_24': cs_24,
    'ops_note': {
        'snapshot': '2026-09-24T07:00:00-05:00',
        'boarders': n_board,
        'board_hrs_snap': bh_snap,
        'board_imp_snap': bh_snap * BOARD_RATE,
        'longest_boarding_h': 8.0,
        'median_boarding_h': 3.6,
        'occ_pct': 85.4,
        'er_dtp_min': 40.0,
        'allocations': {'approved': 4, 'proposed': 4, 'alert_no_bed': 2, 'overridden': 0},
        'day_rn_gaps': ['OPD Medicine -1'],
        'day_tech_gaps': ['Pediatrics tech -1'],
        'night_23_gaps': ['Surgical RN -1'],
        'clinics_open': True,
        'lwbs_23': lwbs23,
        'lwbs_24_partial': lwbs24,
        'opd_visits_23': opd_visits_23,
        'net23': round(net23, 2), 'exp23': round(exp23_tot, 2), 'margin23': round(margin23, 1),
        'ot23': round(ot23_tot, 2), 'cash23': round(cash23, 2),
        'mtd_margin': round(100.0 * (mtd_net - mtd_exp) / mtd_net, 1) if mtd_net else 0,
        'mtd_net': round(mtd_net, 2), 'mtd_exp': round(mtd_exp, 2),
    },
}

(FIN / '_brief_summary.json').write_text(json.dumps(summary, indent=2, default=float))

(FIN / 'SNAPSHOT_SYNC.md').write_text(f"""# Finance SNAPSHOT sync

**Ops SNAPSHOT:** `2026-09-24T07:00:00-05:00` America/Chicago  
**Finance advanced (this refresh):**
- **2026-09-23** closed as **full day** (`is_partial_day=0`) — was morning-only stub.
- **2026-09-24** morning **partial** through 07:00 (`is_partial_day=1`).
- **AR aging** `snapshot_date` → **2026-09-24**.
- Charts under `finance/charts/` refreshed.

**Method:** {tmpl_str} Wednesday revenue/expense template scaled to Wed 23 Sep ER+Casualty+OPD wait arrivals ({arr23} ≈ {arr16} on {tmpl_date.day} Sep × {scale23:.4f}); OT from staffing hours × **${OT_RATE:.0f}**. Closed Sep 23 boarding hours set to **{bh23_kpi}h** (continuation from Sep 22 KPI 100.0h; ops still ~10 boarders / 41.2h residual). Boarding contribution = boarded-hours × **EXAMPLE ${BOARD_RATE:.0f}**; LWBS × **EXAMPLE ${LWBS_RATE:.0f}** (encounters LWBS=**{lwbs23}** on 23 Sep). Thursday partial scales closed Wed by pre-07 arrival share ({pre24}/{arr23}). Synthetic / de-identified only.

**Last full financial day for CFO briefs:** **23 Sep 2026**. Sep 24 partial is not annualizable. Clinics OPEN Thursday.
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
print(f'Sep23 net ${net23:,.0f} exp ${exp23_tot:,.0f} margin {margin23:.1f}% OT ${ot23_tot:,.0f} cash ${cash23:,.0f}')
print(f'Sep24 partial net ${net24:,.0f} exp ${exp24_tot:,.0f} OT ${ot24_tot:,.0f}')
print(f'MTD net ${mtd_net:,.0f} vs bud ${mtd_bud_net:,.0f} ({100*(mtd_net/mtd_bud_net-1):+.1f}%)')
print(f'MTD exp ${mtd_exp:,.0f} vs bud ${mtd_bud_exp:,.0f} ({100*(mtd_exp/mtd_bud_exp-1):+.1f}%)')
print(f'MTD margin {100*(mtd_net-mtd_exp)/mtd_net:.1f}%')
print(f'Board snap {n_board} / {bh_snap:.1f}h → ${bh_snap*BOARD_RATE:,.0f}')
print(f'Top gaps: {top_gaps}')
print('den23', den23, 'mtd_den', mtd_den)
print('kpi flags', kpi[kpi.date.isin(['2026-09-23','2026-09-24'])][['date','is_partial_day','net_revenue','ot_dollars','boarding_hours','lwbs_count']].to_string())
print('ph23 top', dict(list(ph23.head(6).items())))
print('sur_dot', sur_dot_23, sur_dot_24, 'vs16', sur_dot_16)
print('DONE')
