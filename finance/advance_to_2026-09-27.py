"""Advance finance SNAPSHOT to 2026-09-27 07:00: close Sep 26 full, add Sep 27 partial."""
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
SNAP = datetime(2026, 9, 27, 7, 0, tzinfo=TZ)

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


# --- volumes: Sep 19 Saturday template for Sep 26 Saturday ---
arr19 = day_arrivals_eco(date(2026, 9, 19))
tmpl_date = date(2026, 9, 19)
tmpl_str = '2026-09-19'
if arr19 == 0 or tmpl_str not in set(rev['date']):
    arr19 = day_arrivals_eco(date(2026, 9, 12))
    tmpl_date = date(2026, 9, 12)
    tmpl_str = '2026-09-12'
    print(f'Fallback to Sep 12 Saturday template; arrivals={arr19}')

arr25 = day_arrivals_eco(date(2026, 9, 25))
arr26 = day_arrivals_eco(date(2026, 9, 26))
pre26 = pre07_arrivals(date(2026, 9, 26))
pre27 = pre07_arrivals(date(2026, 9, 27))
scale26 = arr26 / arr19 if arr19 else 1.0
print(f'Template {tmpl_str} arrivals={arr19}, Sep26={arr26}, scale26={scale26:.4f}')
print(f'Sep25 arrivals={arr25}; pre07 Sep26={pre26}, Sep27={pre27}')

# Full-day Sep 26 OT
ot26 = ot_by_cc(date(2026, 9, 26))
# Partial Sep 27 OT: overnight night 26 Sep + day shift 27 Sep known at 07:00
night26 = staff[(staff['shift_date'] == date(2026, 9, 26)) & (staff['shift'] == 'night')]
day27 = staff[(staff['shift_date'] == date(2026, 9, 27)) & (staff['shift'] == 'day')]
ot27 = ot_by_cc_for_rows(pd.concat([night26, day27], ignore_index=True))
print('OT26 full total', round(sum(ot26.values()), 2), ot26)
print('OT27 partial total', round(sum(ot27.values()), 2), ot27)

# Boarding hours closed Sep 26: continue 100.0h (residual still ~10 / 41.2h into Sunday)
bh26_kpi = 100.0
n_board, bh_snap = snap_board_hours()
if abs(bh_snap - 41.2) < 0.05:
    bh_snap = 41.2
print('board hrs Sep26 kpi_use', bh26_kpi, 'snap', n_board, round(bh_snap, 1))

# LWBS
s26 = pd.Timestamp(datetime(2026, 9, 26, 0, 0, tzinfo=TZ))
e27 = pd.Timestamp(datetime(2026, 9, 27, 0, 0, tzinfo=TZ))
e27_0700 = pd.Timestamp(SNAP)
day26_enc = enc[(enc['arrival_ts'] >= s26) & (enc['arrival_ts'] < e27)]
lwbs26 = int((day26_enc['current_status'] == 'left_without_being_seen').sum())
part27_enc = enc[(enc['arrival_ts'] >= e27) & (enc['arrival_ts'] < e27_0700)]
lwbs27 = int((part27_enc['current_status'] == 'left_without_being_seen').sum())
print('lwbs26', lwbs26, 'lwbs27', lwbs27)

opd_visits_26 = int((day26_enc['encounter_type'] == 'opd_visit').sum())
opd_visits_27_part = int((part27_enc['encounter_type'] == 'opd_visit').sum())

# --- remove Sep 26 partial stub ---
rev = rev[rev['date'] != '2026-09-26'].copy()
exp = exp[exp['date'] != '2026-09-26'].copy()
kpi = kpi[kpi['date'] != '2026-09-26'].copy()

# --- build Sep 26 full from Saturday template ---
rev_t = rev[rev['date'] == tmpl_str].copy()
exp_t = exp[exp['date'] == tmpl_str].copy()

money_cols = ['gross_charges', 'contractual_adjustments', 'charity_care', 'denials', 'net_revenue', 'cash_collections']
rev26 = rev_t.copy()
rev26['date'] = '2026-09-26'
rev26['is_partial_day'] = 0
for c in money_cols:
    rev26[c] = (rev26[c] * scale26).round(2)
rev26['encounter_count'] = (rev26['encounter_count'] * scale26).round().astype(int)

exp26 = exp_t.copy()
exp26['date'] = '2026-09-26'
exp26['is_partial_day'] = 0
exp26['amount'] = (exp26['amount'] * scale26).round(2)
if 'hours_if_labor' in exp26.columns:
    exp26['hours_if_labor'] = exp26['hours_if_labor'] * scale26

# replace ot_premium with staffing-based; agency $0
exp26 = exp26[exp26['category'] != 'ot_premium'].copy()
exp26.loc[exp26['category'] == 'agency', 'amount'] = 0.0
ot_rows = []
for cc, amt in sorted(ot26.items()):
    if amt <= 0:
        continue
    ot_rows.append({
        'date': '2026-09-26', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 0,
    })
exp26 = pd.concat([exp26, pd.DataFrame(ot_rows)], ignore_index=True)

net26 = float(rev26['net_revenue'].sum())
exp26_tot = float(exp26['amount'].sum())
ot26_tot = float(sum(ot26.values()))
cash26 = float(rev26['cash_collections'].sum())
den26 = float(rev26['denials'].sum())
labor_rn_tech = float(exp26[exp26['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct = 100.0 * labor_rn_tech / net26 if net26 else 0
margin26 = 100.0 * (net26 - exp26_tot) / net26 if net26 else 0
kpi26 = {
    'date': '2026-09-26', 'is_partial_day': 0,
    'net_revenue': round(net26, 2), 'total_expense': round(exp26_tot, 2),
    'operating_margin_pct': round(margin26, 1),
    'labor_as_pct_of_nps': round(labor_pct, 2),
    'ot_dollars': round(ot26_tot, 2),
    'boarding_hours': round(bh26_kpi, 1),
    'boarding_contribution_impact': round(bh26_kpi * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs26,
    'lwbs_estimated_lost_contribution': round(lwbs26 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash26, 2),
}

# --- Sep 27 partial: scale closed Sep 26 by pre-07 share of closed day volumes ---
morning_frac = pre27 / arr26 if arr26 else 0.0
print('morning_frac', morning_frac)

rev27 = rev26.copy()
rev27['date'] = '2026-09-27'
rev27['is_partial_day'] = 1
for c in money_cols:
    rev27[c] = (rev27[c] * morning_frac).round(2)
rev27['encounter_count'] = (rev27['encounter_count'] * morning_frac).round().astype(int)

exp27 = exp26.copy()
exp27['date'] = '2026-09-27'
exp27['is_partial_day'] = 1
exp27['amount'] = (exp27['amount'] * morning_frac).round(2)
if 'hours_if_labor' in exp27.columns:
    exp27['hours_if_labor'] = exp27['hours_if_labor'] * morning_frac
exp27 = exp27[exp27['category'] != 'ot_premium'].copy()
ot27_rows = []
for cc, amt in sorted(ot27.items()):
    if amt <= 0:
        continue
    ot27_rows.append({
        'date': '2026-09-27', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 1,
    })
exp27 = pd.concat([exp27, pd.DataFrame(ot27_rows)], ignore_index=True)

net27 = float(rev27['net_revenue'].sum())
exp27_tot = float(exp27['amount'].sum())
ot27_tot = float(sum(ot27.values()))
cash27 = float(rev27['cash_collections'].sum())
labor27 = float(exp27[exp27['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct27 = 100.0 * labor27 / net27 if net27 else 0
margin27 = 100.0 * (net27 - exp27_tot) / net27 if net27 else 0
kpi27 = {
    'date': '2026-09-27', 'is_partial_day': 1,
    'net_revenue': round(net27, 2), 'total_expense': round(exp27_tot, 2),
    'operating_margin_pct': round(margin27, 1),
    'labor_as_pct_of_nps': round(labor_pct27, 2),
    'ot_dollars': round(ot27_tot, 2),
    'boarding_hours': round(bh_snap, 1),
    'boarding_contribution_impact': round(bh_snap * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs27,
    'lwbs_estimated_lost_contribution': round(lwbs27 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash27, 2),
}

rev = pd.concat([rev, rev26, rev27], ignore_index=True)
exp = pd.concat([exp, exp26, exp27], ignore_index=True)
kpi = pd.concat([kpi, pd.DataFrame([kpi26, kpi27])], ignore_index=True)

# AR aging → 2026-09-27 (small synthetic drift)
ar = ar.copy()
ar['snapshot_date'] = '2026-09-27'
nudge = {
    'medicaid': {'d61_90': 1800, 'total_ar': 1800, 'days_in_ar': 0.1},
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

# --- MTD through Sep 26 (full days only) ---
mtd_days = 26
kpi_mtd = kpi[(kpi['date'] >= '2026-09-01') & (kpi['date'] <= '2026-09-26') & (kpi['is_partial_day'] == 0)]
mtd_net = float(kpi_mtd['net_revenue'].sum())
mtd_exp = float(kpi_mtd['total_expense'].sum())
mtd_ot = float(kpi_mtd['ot_dollars'].sum())
mtd_cash = float(kpi_mtd['cash_collections'].sum())
mtd_board_imp = float(kpi_mtd['boarding_contribution_impact'].sum())
mtd_lwbs = int(kpi_mtd['lwbs_count'].sum())
mtd_lwbs_imp = float(kpi_mtd['lwbs_estimated_lost_contribution'].sum())
rev_mtd = rev[(rev['date'] >= '2026-09-01') & (rev['date'] <= '2026-09-26') & (rev['is_partial_day'] == 0)]
exp_mtd = exp[(exp['date'] >= '2026-09-01') & (exp['date'] <= '2026-09-26') & (exp['is_partial_day'] == 0)]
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

ph26 = exp[(exp['date'] == '2026-09-26') & (exp['category'] == 'pharmacy')].groupby('cost_center_id')['amount'].sum().sort_values(ascending=False)

s26_staff = staff[staff['shift_date'] == date(2026, 9, 26)]
shorts26 = s26_staff[s26_staff['actual_rn'] < s26_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
s27_staff = staff[staff['shift_date'] == date(2026, 9, 27)]
shorts27 = s27_staff[s27_staff['actual_rn'] < s27_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
night_shorts26 = night26[night26['actual_rn'] < night26['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
tech_shorts26 = s26_staff[s26_staff['actual_tech'] < s26_staff['budgeted_tech']][['shift', 'unit', 'budgeted_tech', 'actual_tech', 'hours_overtime', 'sick_calls']].to_dict('records')
tech_shorts27 = s27_staff[s27_staff['actual_tech'] < s27_staff['budgeted_tech']][['shift', 'unit', 'budgeted_tech', 'actual_tech', 'hours_overtime', 'sick_calls']].to_dict('records')

# medications / DOT
med26 = med[med['date'] == '2026-09-26']
med27 = med[med['date'] == '2026-09-27']
sur_dot_26 = int(med26[med26['ward_id'] == 'W-SUR']['antibiotic_dot'].iloc[0]) if len(med26[med26['ward_id'] == 'W-SUR']) else None
sur_dot_27 = int(med27[med27['ward_id'] == 'W-SUR']['antibiotic_dot'].iloc[0]) if len(med27[med27['ward_id'] == 'W-SUR']) else None
sur_dot_19 = int(med[(med['date'] == tmpl_str) & (med['ward_id'] == 'W-SUR')]['antibiotic_dot'].iloc[0]) if len(med[(med['date'] == tmpl_str) & (med['ward_id'] == 'W-SUR')]) else None
stockouts_26 = med26[med26['stockout_flags'].notna()][['ward_id', 'stockout_flags']].to_dict('records')
stockouts_27 = med27[med27['stockout_flags'].notna()][['ward_id', 'stockout_flags']].to_dict('records')
cs_26 = med26[med26['controlled_substance_variance_count'] > 0][['ward_id', 'controlled_substance_variance_count']].to_dict('records')
cs_27 = med27[med27['controlled_substance_variance_count'] > 0][['ward_id', 'controlled_substance_variance_count']].to_dict('records')

# prior KPI for narrative (Fri 25 Sep + template Sat 19)
kpi25 = kpi[kpi['date'] == '2026-09-25'].iloc[0]
kpi19 = kpi[kpi['date'] == tmpl_str].iloc[0]

summary = {
    'net26': net26, 'exp26': exp26_tot, 'margin26': round(margin26, 1),
    'ot26': ot26_tot, 'cash26': cash26, 'labor_pct26': round(labor_pct, 2), 'den26': den26,
    'board_hrs_26': bh26_kpi, 'board_imp_26': bh26_kpi * BOARD_RATE, 'lwbs_26': lwbs26,
    'net27': net27, 'exp27': exp27_tot, 'ot27': ot27_tot,
    'board_hrs_27': bh_snap, 'board_imp_27': bh_snap * BOARD_RATE, 'lwbs_27': lwbs27,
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
    'ot26_by_cc': {k: round(v, 2) for k, v in sorted(ot26.items(), key=lambda x: -x[1])},
    'ot27_by_cc': {k: round(v, 2) for k, v in sorted(ot27.items(), key=lambda x: -x[1])},
    'ph26': {k: float(v) for k, v in ph26.items()},
    'ar': ar.to_dict(orient='records'),
    'agency26': float(exp[(exp['date'] == '2026-09-26') & (exp['category'] == 'agency')]['amount'].sum()),
    'shorts26': shorts26, 'shorts27': shorts27, 'night_shorts26': night_shorts26,
    'tech_shorts26': tech_shorts26, 'tech_shorts27': tech_shorts27,
    'scale26': scale26,
    'arr19': arr19, 'arr26': arr26, 'pre27': pre27, 'morning_frac': morning_frac,
    'tmpl_str': tmpl_str,
    'bh26_choice': '100.0h — continuation from Sep 25 KPI 100.0h; ops still ~10 boarders / 41.2h residual overnight into Sunday',
    'net25_ref': float(kpi25['net_revenue']),
    'margin25_ref': float(kpi25['operating_margin_pct']),
    'ot25_ref': float(kpi25['ot_dollars']),
    'cash25_ref': float(kpi25['cash_collections']),
    'net19_ref': float(kpi19['net_revenue']),
    'margin19_ref': float(kpi19['operating_margin_pct']),
    'opd_visits_26': opd_visits_26,
    'opd_visits_27_part': opd_visits_27_part,
    'sur_dot_26': sur_dot_26, 'sur_dot_27': sur_dot_27, 'sur_dot_19': sur_dot_19,
    'stockouts_26': stockouts_26, 'stockouts_27': stockouts_27,
    'cs_26': cs_26, 'cs_27': cs_27,
    'ops_note': {
        'snapshot': '2026-09-27T07:00:00-05:00',
        'boarders': n_board,
        'board_hrs_snap': bh_snap,
        'board_imp_snap': bh_snap * BOARD_RATE,
        'longest_boarding_h': 8.0,
        'median_boarding_h': 3.6,
        'occ_pct': 85.4,
        'er_dtp_min': 40.0,
        'allocations': {'approved': 4, 'proposed': 4, 'alert_no_bed': 2, 'overridden': 0},
        'day_rn_gaps': ['ICU -1'],
        'day_tech_gaps': [],
        'night_26_gaps': [],
        'clinics_open': False,
        'lwbs_26': lwbs26,
        'lwbs_27_partial': lwbs27,
        'opd_visits_26': opd_visits_26,
        'net26': round(net26, 2), 'exp26': round(exp26_tot, 2), 'margin26': round(margin26, 1),
        'ot26': round(ot26_tot, 2), 'cash26': round(cash26, 2),
        'mtd_margin': round(100.0 * (mtd_net - mtd_exp) / mtd_net, 1) if mtd_net else 0,
        'mtd_net': round(mtd_net, 2), 'mtd_exp': round(mtd_exp, 2),
    },
}

(FIN / '_brief_summary.json').write_text(json.dumps(summary, indent=2, default=float))

(FIN / 'SNAPSHOT_SYNC.md').write_text(f"""# Finance SNAPSHOT sync

**Ops SNAPSHOT:** `2026-09-27T07:00:00-05:00` America/Chicago  
**Finance advanced (this refresh):**
- **2026-09-26** closed as **full day** (`is_partial_day=0`) — was morning-only stub.
- **2026-09-27** morning **partial** through 07:00 (`is_partial_day=1`).
- **AR aging** `snapshot_date` → **2026-09-27**.
- Charts under `finance/charts/` refreshed.

**Method:** {tmpl_str} Saturday revenue/expense template scaled to Sat 26 Sep ER+Casualty+OPD wait arrivals ({arr26} ≈ {arr19} on {tmpl_date.day} Sep × {scale26:.4f}); OT from staffing hours × **${OT_RATE:.0f}**. Closed Sep 26 boarding hours set to **{bh26_kpi}h** (continuation from Sep 25 KPI 100.0h; ops still ~10 boarders / 41.2h residual). Boarding contribution = boarded-hours × **EXAMPLE ${BOARD_RATE:.0f}**; LWBS × **EXAMPLE ${LWBS_RATE:.0f}** (encounters LWBS=**{lwbs26}** on 26 Sep). Sunday partial scales closed Sat by pre-07 arrival share ({pre27}/{arr26}). Synthetic / de-identified only.

**Last full financial day for CFO briefs:** **26 Sep 2026**. Sep 27 partial is not annualizable. Clinics CLOSED Sunday — still cover inpatient/ER labor and boarding.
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
print(f'Sep26 net ${net26:,.0f} exp ${exp26_tot:,.0f} margin {margin26:.1f}% OT ${ot26_tot:,.0f} cash ${cash26:,.0f}')
print(f'Sep27 partial net ${net27:,.0f} exp ${exp27_tot:,.0f} OT ${ot27_tot:,.0f}')
print(f'MTD net ${mtd_net:,.0f} vs bud ${mtd_bud_net:,.0f} ({100*(mtd_net/mtd_bud_net-1):+.1f}%)')
print(f'MTD exp ${mtd_exp:,.0f} vs bud ${mtd_bud_exp:,.0f} ({100*(mtd_exp/mtd_bud_exp-1):+.1f}%)')
print(f'MTD margin {100*(mtd_net-mtd_exp)/mtd_net:.1f}%')
print(f'Board snap {n_board} / {bh_snap:.1f}h → ${bh_snap*BOARD_RATE:,.0f}')
print(f'Top gaps: {top_gaps}')
print('den26', den26, 'mtd_den', mtd_den)
print('kpi flags', kpi[kpi.date.isin(['2026-09-26','2026-09-27'])][['date','is_partial_day','net_revenue','ot_dollars','boarding_hours','lwbs_count']].to_string())
print('ph26 top', dict(list(ph26.head(6).items())))
print('sur_dot', sur_dot_26, sur_dot_27, 'vs19', sur_dot_19)
print('ot26_by_cc', dict(sorted(ot26.items(), key=lambda x: -x[1])))
print('ot27_by_cc', dict(sorted(ot27.items(), key=lambda x: -x[1])))
print('shorts26', shorts26)
print('shorts27', shorts27)
print('DONE')
