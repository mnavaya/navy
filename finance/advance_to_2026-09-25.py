"""Advance finance SNAPSHOT to 2026-09-25 07:00: close Sep 24 full, add Sep 25 partial."""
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
SNAP = datetime(2026, 9, 25, 7, 0, tzinfo=TZ)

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


# --- volumes: Sep 17 Thursday template for Sep 24 Thursday ---
arr17 = day_arrivals_eco(date(2026, 9, 17))
tmpl_date = date(2026, 9, 17)
tmpl_str = '2026-09-17'
if arr17 == 0 or tmpl_str not in set(rev['date']):
    arr17 = day_arrivals_eco(date(2026, 9, 10))
    tmpl_date = date(2026, 9, 10)
    tmpl_str = '2026-09-10'
    print(f'Fallback to Sep 10 Thursday template; arrivals={arr17}')

arr23 = day_arrivals_eco(date(2026, 9, 23))
arr24 = day_arrivals_eco(date(2026, 9, 24))
pre24 = pre07_arrivals(date(2026, 9, 24))
pre25 = pre07_arrivals(date(2026, 9, 25))
scale24 = arr24 / arr17 if arr17 else 1.0
print(f'Template {tmpl_str} arrivals={arr17}, Sep24={arr24}, scale24={scale24:.4f}')
print(f'Sep23 arrivals={arr23}; pre07 Sep24={pre24}, Sep25={pre25}')

# Full-day Sep 24 OT
ot24 = ot_by_cc(date(2026, 9, 24))
# Partial Sep 25 OT: overnight night 24 Sep + day shift 25 Sep known at 07:00
night24 = staff[(staff['shift_date'] == date(2026, 9, 24)) & (staff['shift'] == 'night')]
day25 = staff[(staff['shift_date'] == date(2026, 9, 25)) & (staff['shift'] == 'day')]
ot25 = ot_by_cc_for_rows(pd.concat([night24, day25], ignore_index=True))
print('OT24 full total', round(sum(ot24.values()), 2), ot24)
print('OT25 partial total', round(sum(ot25.values()), 2), ot25)

# Boarding hours closed Sep 24: continue 100.0h (residual still ~10 / 41.2h into Friday)
bh24_kpi = 100.0
n_board, bh_snap = snap_board_hours()
if abs(bh_snap - 41.2) < 0.05:
    bh_snap = 41.2
print('board hrs Sep24 kpi_use', bh24_kpi, 'snap', n_board, round(bh_snap, 1))

# LWBS
s24 = pd.Timestamp(datetime(2026, 9, 24, 0, 0, tzinfo=TZ))
e25 = pd.Timestamp(datetime(2026, 9, 25, 0, 0, tzinfo=TZ))
e25_0700 = pd.Timestamp(SNAP)
day24_enc = enc[(enc['arrival_ts'] >= s24) & (enc['arrival_ts'] < e25)]
lwbs24 = int((day24_enc['current_status'] == 'left_without_being_seen').sum())
part25_enc = enc[(enc['arrival_ts'] >= e25) & (enc['arrival_ts'] < e25_0700)]
lwbs25 = int((part25_enc['current_status'] == 'left_without_being_seen').sum())
print('lwbs24', lwbs24, 'lwbs25', lwbs25)

opd_visits_24 = int((day24_enc['encounter_type'] == 'opd_visit').sum())
opd_visits_25_part = int((part25_enc['encounter_type'] == 'opd_visit').sum())

# --- remove Sep 24 partial stub ---
rev = rev[rev['date'] != '2026-09-24'].copy()
exp = exp[exp['date'] != '2026-09-24'].copy()
kpi = kpi[kpi['date'] != '2026-09-24'].copy()

# --- build Sep 24 full from Thursday template ---
rev_t = rev[rev['date'] == tmpl_str].copy()
exp_t = exp[exp['date'] == tmpl_str].copy()

money_cols = ['gross_charges', 'contractual_adjustments', 'charity_care', 'denials', 'net_revenue', 'cash_collections']
rev24 = rev_t.copy()
rev24['date'] = '2026-09-24'
rev24['is_partial_day'] = 0
for c in money_cols:
    rev24[c] = (rev24[c] * scale24).round(2)
rev24['encounter_count'] = (rev24['encounter_count'] * scale24).round().astype(int)

exp24 = exp_t.copy()
exp24['date'] = '2026-09-24'
exp24['is_partial_day'] = 0
exp24['amount'] = (exp24['amount'] * scale24).round(2)
if 'hours_if_labor' in exp24.columns:
    exp24['hours_if_labor'] = exp24['hours_if_labor'] * scale24

# replace ot_premium with staffing-based; agency $0
exp24 = exp24[exp24['category'] != 'ot_premium'].copy()
exp24.loc[exp24['category'] == 'agency', 'amount'] = 0.0
ot_rows = []
for cc, amt in sorted(ot24.items()):
    if amt <= 0:
        continue
    ot_rows.append({
        'date': '2026-09-24', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 0,
    })
exp24 = pd.concat([exp24, pd.DataFrame(ot_rows)], ignore_index=True)

net24 = float(rev24['net_revenue'].sum())
exp24_tot = float(exp24['amount'].sum())
ot24_tot = float(sum(ot24.values()))
cash24 = float(rev24['cash_collections'].sum())
den24 = float(rev24['denials'].sum())
labor_rn_tech = float(exp24[exp24['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct = 100.0 * labor_rn_tech / net24 if net24 else 0
margin24 = 100.0 * (net24 - exp24_tot) / net24 if net24 else 0
kpi24 = {
    'date': '2026-09-24', 'is_partial_day': 0,
    'net_revenue': round(net24, 2), 'total_expense': round(exp24_tot, 2),
    'operating_margin_pct': round(margin24, 1),
    'labor_as_pct_of_nps': round(labor_pct, 2),
    'ot_dollars': round(ot24_tot, 2),
    'boarding_hours': round(bh24_kpi, 1),
    'boarding_contribution_impact': round(bh24_kpi * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs24,
    'lwbs_estimated_lost_contribution': round(lwbs24 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash24, 2),
}

# --- Sep 25 partial: scale closed Sep 24 by pre-07 share of closed day volumes ---
morning_frac = pre25 / arr24 if arr24 else 0.0
print('morning_frac', morning_frac)

rev25 = rev24.copy()
rev25['date'] = '2026-09-25'
rev25['is_partial_day'] = 1
for c in money_cols:
    rev25[c] = (rev25[c] * morning_frac).round(2)
rev25['encounter_count'] = (rev25['encounter_count'] * morning_frac).round().astype(int)

exp25 = exp24.copy()
exp25['date'] = '2026-09-25'
exp25['is_partial_day'] = 1
exp25['amount'] = (exp25['amount'] * morning_frac).round(2)
if 'hours_if_labor' in exp25.columns:
    exp25['hours_if_labor'] = exp25['hours_if_labor'] * morning_frac
exp25 = exp25[exp25['category'] != 'ot_premium'].copy()
ot25_rows = []
for cc, amt in sorted(ot25.items()):
    if amt <= 0:
        continue
    ot25_rows.append({
        'date': '2026-09-25', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 1,
    })
exp25 = pd.concat([exp25, pd.DataFrame(ot25_rows)], ignore_index=True)

net25 = float(rev25['net_revenue'].sum())
exp25_tot = float(exp25['amount'].sum())
ot25_tot = float(sum(ot25.values()))
cash25 = float(rev25['cash_collections'].sum())
labor25 = float(exp25[exp25['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct25 = 100.0 * labor25 / net25 if net25 else 0
margin25 = 100.0 * (net25 - exp25_tot) / net25 if net25 else 0
kpi25 = {
    'date': '2026-09-25', 'is_partial_day': 1,
    'net_revenue': round(net25, 2), 'total_expense': round(exp25_tot, 2),
    'operating_margin_pct': round(margin25, 1),
    'labor_as_pct_of_nps': round(labor_pct25, 2),
    'ot_dollars': round(ot25_tot, 2),
    'boarding_hours': round(bh_snap, 1),
    'boarding_contribution_impact': round(bh_snap * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs25,
    'lwbs_estimated_lost_contribution': round(lwbs25 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash25, 2),
}

rev = pd.concat([rev, rev24, rev25], ignore_index=True)
exp = pd.concat([exp, exp24, exp25], ignore_index=True)
kpi = pd.concat([kpi, pd.DataFrame([kpi24, kpi25])], ignore_index=True)

# AR aging → 2026-09-25 (small synthetic drift)
ar = ar.copy()
ar['snapshot_date'] = '2026-09-25'
nudge = {
    'medicaid': {'d61_90': 1800, 'total_ar': 1800, 'days_in_ar': 0.1},
    'self_pay': {'d90_plus': 900, 'total_ar': 900, 'days_in_ar': 0.1},
    'commercial': {'current_0_30': 3800, 'total_ar': 3800, 'days_in_ar': -0.1},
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

# --- MTD through Sep 24 (full days only) ---
mtd_days = 24
kpi_mtd = kpi[(kpi['date'] >= '2026-09-01') & (kpi['date'] <= '2026-09-24') & (kpi['is_partial_day'] == 0)]
mtd_net = float(kpi_mtd['net_revenue'].sum())
mtd_exp = float(kpi_mtd['total_expense'].sum())
mtd_ot = float(kpi_mtd['ot_dollars'].sum())
mtd_cash = float(kpi_mtd['cash_collections'].sum())
mtd_board_imp = float(kpi_mtd['boarding_contribution_impact'].sum())
mtd_lwbs = int(kpi_mtd['lwbs_count'].sum())
mtd_lwbs_imp = float(kpi_mtd['lwbs_estimated_lost_contribution'].sum())
rev_mtd = rev[(rev['date'] >= '2026-09-01') & (rev['date'] <= '2026-09-24') & (rev['is_partial_day'] == 0)]
exp_mtd = exp[(exp['date'] >= '2026-09-01') & (exp['date'] <= '2026-09-24') & (exp['is_partial_day'] == 0)]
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

ph24 = exp[(exp['date'] == '2026-09-24') & (exp['category'] == 'pharmacy')].groupby('cost_center_id')['amount'].sum().sort_values(ascending=False)

s24_staff = staff[staff['shift_date'] == date(2026, 9, 24)]
shorts24 = s24_staff[s24_staff['actual_rn'] < s24_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
s25_staff = staff[staff['shift_date'] == date(2026, 9, 25)]
shorts25 = s25_staff[s25_staff['actual_rn'] < s25_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
night_shorts24 = night24[night24['actual_rn'] < night24['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
tech_shorts24 = s24_staff[s24_staff['actual_tech'] < s24_staff['budgeted_tech']][['shift', 'unit', 'budgeted_tech', 'actual_tech', 'hours_overtime', 'sick_calls']].to_dict('records')
tech_shorts25 = s25_staff[s25_staff['actual_tech'] < s25_staff['budgeted_tech']][['shift', 'unit', 'budgeted_tech', 'actual_tech', 'hours_overtime', 'sick_calls']].to_dict('records')

# medications / DOT
med24 = med[med['date'] == '2026-09-24']
med25 = med[med['date'] == '2026-09-25']
sur_dot_24 = int(med24[med24['ward_id'] == 'W-SUR']['antibiotic_dot'].iloc[0]) if len(med24[med24['ward_id'] == 'W-SUR']) else None
sur_dot_25 = int(med25[med25['ward_id'] == 'W-SUR']['antibiotic_dot'].iloc[0]) if len(med25[med25['ward_id'] == 'W-SUR']) else None
sur_dot_17 = int(med[(med['date'] == '2026-09-17') & (med['ward_id'] == 'W-SUR')]['antibiotic_dot'].iloc[0]) if len(med[(med['date'] == '2026-09-17') & (med['ward_id'] == 'W-SUR')]) else None
stockouts_24 = med24[med24['stockout_flags'].notna()][['ward_id', 'stockout_flags']].to_dict('records')
stockouts_25 = med25[med25['stockout_flags'].notna()][['ward_id', 'stockout_flags']].to_dict('records')
cs_24 = med24[med24['controlled_substance_variance_count'] > 0][['ward_id', 'controlled_substance_variance_count']].to_dict('records')
cs_25 = med25[med25['controlled_substance_variance_count'] > 0][['ward_id', 'controlled_substance_variance_count']].to_dict('records')

# prior KPI for narrative (Wed 23 Sep + template Thu 17)
kpi23 = kpi[kpi['date'] == '2026-09-23'].iloc[0]
kpi17 = kpi[kpi['date'] == tmpl_str].iloc[0]

summary = {
    'net24': net24, 'exp24': exp24_tot, 'margin24': round(margin24, 1),
    'ot24': ot24_tot, 'cash24': cash24, 'labor_pct24': round(labor_pct, 2), 'den24': den24,
    'board_hrs_24': bh24_kpi, 'board_imp_24': bh24_kpi * BOARD_RATE, 'lwbs_24': lwbs24,
    'net25': net25, 'exp25': exp25_tot, 'ot25': ot25_tot,
    'board_hrs_25': bh_snap, 'board_imp_25': bh_snap * BOARD_RATE, 'lwbs_25': lwbs25,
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
    'ot24_by_cc': {k: round(v, 2) for k, v in sorted(ot24.items(), key=lambda x: -x[1])},
    'ot25_by_cc': {k: round(v, 2) for k, v in sorted(ot25.items(), key=lambda x: -x[1])},
    'ph24': {k: float(v) for k, v in ph24.items()},
    'ar': ar.to_dict(orient='records'),
    'agency24': float(exp[(exp['date'] == '2026-09-24') & (exp['category'] == 'agency')]['amount'].sum()),
    'shorts24': shorts24, 'shorts25': shorts25, 'night_shorts24': night_shorts24,
    'tech_shorts24': tech_shorts24, 'tech_shorts25': tech_shorts25,
    'scale24': scale24,
    'arr17': arr17, 'arr24': arr24, 'pre25': pre25, 'morning_frac': morning_frac,
    'tmpl_str': tmpl_str,
    'bh24_choice': '100.0h — continuation from Sep 23 KPI 100.0h; ops still ~10 boarders / 41.2h residual overnight into Friday',
    'net23_ref': float(kpi23['net_revenue']),
    'margin23_ref': float(kpi23['operating_margin_pct']),
    'ot23_ref': float(kpi23['ot_dollars']),
    'cash23_ref': float(kpi23['cash_collections']),
    'net17_ref': float(kpi17['net_revenue']),
    'margin17_ref': float(kpi17['operating_margin_pct']),
    'opd_visits_24': opd_visits_24,
    'opd_visits_25_part': opd_visits_25_part,
    'sur_dot_24': sur_dot_24, 'sur_dot_25': sur_dot_25, 'sur_dot_17': sur_dot_17,
    'stockouts_24': stockouts_24, 'stockouts_25': stockouts_25,
    'cs_24': cs_24, 'cs_25': cs_25,
    'ops_note': {
        'snapshot': '2026-09-25T07:00:00-05:00',
        'boarders': n_board,
        'board_hrs_snap': bh_snap,
        'board_imp_snap': bh_snap * BOARD_RATE,
        'longest_boarding_h': 8.0,
        'median_boarding_h': 3.6,
        'occ_pct': 85.4,
        'er_dtp_min': 40.0,
        'allocations': {'approved': 4, 'proposed': 4, 'alert_no_bed': 2, 'overridden': 0},
        'day_rn_gaps': ['ICU -1', 'OPD Medicine -1'],
        'day_tech_gaps': [],
        'night_24_gaps': ['ER RN -1'],
        'clinics_open': True,
        'lwbs_24': lwbs24,
        'lwbs_25_partial': lwbs25,
        'opd_visits_24': opd_visits_24,
        'net24': round(net24, 2), 'exp24': round(exp24_tot, 2), 'margin24': round(margin24, 1),
        'ot24': round(ot24_tot, 2), 'cash24': round(cash24, 2),
        'mtd_margin': round(100.0 * (mtd_net - mtd_exp) / mtd_net, 1) if mtd_net else 0,
        'mtd_net': round(mtd_net, 2), 'mtd_exp': round(mtd_exp, 2),
    },
}

(FIN / '_brief_summary.json').write_text(json.dumps(summary, indent=2, default=float))

(FIN / 'SNAPSHOT_SYNC.md').write_text(f"""# Finance SNAPSHOT sync

**Ops SNAPSHOT:** `2026-09-25T07:00:00-05:00` America/Chicago  
**Finance advanced (this refresh):**
- **2026-09-24** closed as **full day** (`is_partial_day=0`) — was morning-only stub.
- **2026-09-25** morning **partial** through 07:00 (`is_partial_day=1`).
- **AR aging** `snapshot_date` → **2026-09-25**.
- Charts under `finance/charts/` refreshed.

**Method:** {tmpl_str} Thursday revenue/expense template scaled to Thu 24 Sep ER+Casualty+OPD wait arrivals ({arr24} ≈ {arr17} on {tmpl_date.day} Sep × {scale24:.4f}); OT from staffing hours × **${OT_RATE:.0f}**. Closed Sep 24 boarding hours set to **{bh24_kpi}h** (continuation from Sep 23 KPI 100.0h; ops still ~10 boarders / 41.2h residual). Boarding contribution = boarded-hours × **EXAMPLE ${BOARD_RATE:.0f}**; LWBS × **EXAMPLE ${LWBS_RATE:.0f}** (encounters LWBS=**{lwbs24}** on 24 Sep). Friday partial scales closed Thu by pre-07 arrival share ({pre25}/{arr24}). Synthetic / de-identified only.

**Last full financial day for CFO briefs:** **24 Sep 2026**. Sep 25 partial is not annualizable. Clinics OPEN Friday.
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
print(f'Sep24 net ${net24:,.0f} exp ${exp24_tot:,.0f} margin {margin24:.1f}% OT ${ot24_tot:,.0f} cash ${cash24:,.0f}')
print(f'Sep25 partial net ${net25:,.0f} exp ${exp25_tot:,.0f} OT ${ot25_tot:,.0f}')
print(f'MTD net ${mtd_net:,.0f} vs bud ${mtd_bud_net:,.0f} ({100*(mtd_net/mtd_bud_net-1):+.1f}%)')
print(f'MTD exp ${mtd_exp:,.0f} vs bud ${mtd_bud_exp:,.0f} ({100*(mtd_exp/mtd_bud_exp-1):+.1f}%)')
print(f'MTD margin {100*(mtd_net-mtd_exp)/mtd_net:.1f}%')
print(f'Board snap {n_board} / {bh_snap:.1f}h → ${bh_snap*BOARD_RATE:,.0f}')
print(f'Top gaps: {top_gaps}')
print('den24', den24, 'mtd_den', mtd_den)
print('kpi flags', kpi[kpi.date.isin(['2026-09-24','2026-09-25'])][['date','is_partial_day','net_revenue','ot_dollars','boarding_hours','lwbs_count']].to_string())
print('ph24 top', dict(list(ph24.head(6).items())))
print('sur_dot', sur_dot_24, sur_dot_25, 'vs17', sur_dot_17)
print('ot24_by_cc', dict(sorted(ot24.items(), key=lambda x: -x[1])))
print('ot25_by_cc', dict(sorted(ot25.items(), key=lambda x: -x[1])))
print('shorts24', shorts24)
print('shorts25', shorts25)
print('DONE')
