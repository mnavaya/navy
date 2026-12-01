"""Advance finance SNAPSHOT to 2026-09-22 07:00: close Sep 21 full, add Sep 22 partial."""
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
SNAP = datetime(2026, 9, 22, 7, 0, tzinfo=TZ)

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


# --- volumes: Sep 14 Monday template for Sep 21 Monday ---
arr14 = day_arrivals_eco(date(2026, 9, 14))
tmpl_date = date(2026, 9, 14)
tmpl_str = '2026-09-14'
if arr14 == 0 or tmpl_str not in set(rev['date']):
    arr14 = day_arrivals_eco(date(2026, 9, 7))
    tmpl_date = date(2026, 9, 7)
    tmpl_str = '2026-09-07'
    print(f'Fallback to Sep 7 Monday template; arrivals={arr14}')

arr20 = day_arrivals_eco(date(2026, 9, 20))
arr21 = day_arrivals_eco(date(2026, 9, 21))
pre21 = pre07_arrivals(date(2026, 9, 21))
pre22 = pre07_arrivals(date(2026, 9, 22))
scale21 = arr21 / arr14 if arr14 else 1.0
print(f'Template {tmpl_str} arrivals={arr14}, Sep21={arr21}, scale21={scale21:.4f}')
print(f'Sep20 arrivals={arr20}; pre07 Sep21={pre21}, Sep22={pre22}')

# Full-day Sep 21 OT
ot21 = ot_by_cc(date(2026, 9, 21))
# Partial Sep 22 OT: overnight night 21 Sep + day shift 22 Sep known at 07:00
night21 = staff[(staff['shift_date'] == date(2026, 9, 21)) & (staff['shift'] == 'night')]
day22 = staff[(staff['shift_date'] == date(2026, 9, 22)) & (staff['shift'] == 'day')]
ot22 = ot_by_cc_for_rows(pd.concat([night21, day22], ignore_index=True))
print('OT21 full total', round(sum(ot21.values()), 2), ot21)
print('OT22 partial total', round(sum(ot22.values()), 2), ot22)

# Boarding hours closed Sep 21: continue 100.0h (residual still ~10 / 41.2h into Tuesday)
bh21_kpi = 100.0
n_board, bh_snap = snap_board_hours()
if abs(bh_snap - 41.2) < 0.05:
    bh_snap = 41.2
print('board hrs Sep21 kpi_use', bh21_kpi, 'snap', n_board, round(bh_snap, 1))

# LWBS
s21 = pd.Timestamp(datetime(2026, 9, 21, 0, 0, tzinfo=TZ))
e22 = pd.Timestamp(datetime(2026, 9, 22, 0, 0, tzinfo=TZ))
e22_0700 = pd.Timestamp(SNAP)
day21_enc = enc[(enc['arrival_ts'] >= s21) & (enc['arrival_ts'] < e22)]
lwbs21 = int((day21_enc['current_status'] == 'left_without_being_seen').sum())
part22_enc = enc[(enc['arrival_ts'] >= e22) & (enc['arrival_ts'] < e22_0700)]
lwbs22 = int((part22_enc['current_status'] == 'left_without_being_seen').sum())
print('lwbs21', lwbs21, 'lwbs22', lwbs22)

opd_visits_21 = int((day21_enc['encounter_type'] == 'opd_visit').sum())
opd_visits_22_part = int((part22_enc['encounter_type'] == 'opd_visit').sum())

# --- remove Sep 21 partial stub ---
rev = rev[rev['date'] != '2026-09-21'].copy()
exp = exp[exp['date'] != '2026-09-21'].copy()
kpi = kpi[kpi['date'] != '2026-09-21'].copy()

# --- build Sep 21 full from Monday template ---
rev_t = rev[rev['date'] == tmpl_str].copy()
exp_t = exp[exp['date'] == tmpl_str].copy()

money_cols = ['gross_charges', 'contractual_adjustments', 'charity_care', 'denials', 'net_revenue', 'cash_collections']
rev21 = rev_t.copy()
rev21['date'] = '2026-09-21'
rev21['is_partial_day'] = 0
for c in money_cols:
    rev21[c] = (rev21[c] * scale21).round(2)
rev21['encounter_count'] = (rev21['encounter_count'] * scale21).round().astype(int)

exp21 = exp_t.copy()
exp21['date'] = '2026-09-21'
exp21['is_partial_day'] = 0
exp21['amount'] = (exp21['amount'] * scale21).round(2)
if 'hours_if_labor' in exp21.columns:
    exp21['hours_if_labor'] = exp21['hours_if_labor'] * scale21

# replace ot_premium with staffing-based; agency $0
exp21 = exp21[exp21['category'] != 'ot_premium'].copy()
exp21.loc[exp21['category'] == 'agency', 'amount'] = 0.0
ot_rows = []
for cc, amt in sorted(ot21.items()):
    if amt <= 0:
        continue
    ot_rows.append({
        'date': '2026-09-21', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 0,
    })
exp21 = pd.concat([exp21, pd.DataFrame(ot_rows)], ignore_index=True)

net21 = float(rev21['net_revenue'].sum())
exp21_tot = float(exp21['amount'].sum())
ot21_tot = float(sum(ot21.values()))
cash21 = float(rev21['cash_collections'].sum())
den21 = float(rev21['denials'].sum())
labor_rn_tech = float(exp21[exp21['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct = 100.0 * labor_rn_tech / net21 if net21 else 0
margin21 = 100.0 * (net21 - exp21_tot) / net21 if net21 else 0
kpi21 = {
    'date': '2026-09-21', 'is_partial_day': 0,
    'net_revenue': round(net21, 2), 'total_expense': round(exp21_tot, 2),
    'operating_margin_pct': round(margin21, 1),
    'labor_as_pct_of_nps': round(labor_pct, 2),
    'ot_dollars': round(ot21_tot, 2),
    'boarding_hours': round(bh21_kpi, 1),
    'boarding_contribution_impact': round(bh21_kpi * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs21,
    'lwbs_estimated_lost_contribution': round(lwbs21 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash21, 2),
}

# --- Sep 22 partial: scale closed Sep 21 by pre-07 share of closed day volumes ---
morning_frac = pre22 / arr21 if arr21 else 0.0
print('morning_frac', morning_frac)

rev22 = rev21.copy()
rev22['date'] = '2026-09-22'
rev22['is_partial_day'] = 1
for c in money_cols:
    rev22[c] = (rev22[c] * morning_frac).round(2)
rev22['encounter_count'] = (rev22['encounter_count'] * morning_frac).round().astype(int)

exp22 = exp21.copy()
exp22['date'] = '2026-09-22'
exp22['is_partial_day'] = 1
exp22['amount'] = (exp22['amount'] * morning_frac).round(2)
if 'hours_if_labor' in exp22.columns:
    exp22['hours_if_labor'] = exp22['hours_if_labor'] * morning_frac
exp22 = exp22[exp22['category'] != 'ot_premium'].copy()
ot22_rows = []
for cc, amt in sorted(ot22.items()):
    if amt <= 0:
        continue
    ot22_rows.append({
        'date': '2026-09-22', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 1,
    })
exp22 = pd.concat([exp22, pd.DataFrame(ot22_rows)], ignore_index=True)

net22 = float(rev22['net_revenue'].sum())
exp22_tot = float(exp22['amount'].sum())
ot22_tot = float(sum(ot22.values()))
cash22 = float(rev22['cash_collections'].sum())
labor22 = float(exp22[exp22['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct22 = 100.0 * labor22 / net22 if net22 else 0
margin22 = 100.0 * (net22 - exp22_tot) / net22 if net22 else 0
kpi22 = {
    'date': '2026-09-22', 'is_partial_day': 1,
    'net_revenue': round(net22, 2), 'total_expense': round(exp22_tot, 2),
    'operating_margin_pct': round(margin22, 1),
    'labor_as_pct_of_nps': round(labor_pct22, 2),
    'ot_dollars': round(ot22_tot, 2),
    'boarding_hours': round(bh_snap, 1),
    'boarding_contribution_impact': round(bh_snap * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs22,
    'lwbs_estimated_lost_contribution': round(lwbs22 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash22, 2),
}

rev = pd.concat([rev, rev21, rev22], ignore_index=True)
exp = pd.concat([exp, exp21, exp22], ignore_index=True)
kpi = pd.concat([kpi, pd.DataFrame([kpi21, kpi22])], ignore_index=True)

# AR aging → 2026-09-22 (small synthetic drift)
ar = ar.copy()
ar['snapshot_date'] = '2026-09-22'
nudge = {
    'medicaid': {'d61_90': 2300, 'total_ar': 2300, 'days_in_ar': 0.1},
    'self_pay': {'d90_plus': 1250, 'total_ar': 1250, 'days_in_ar': 0.1},
    'commercial': {'current_0_30': 5100, 'total_ar': 5100, 'days_in_ar': -0.1},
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

# --- MTD through Sep 21 (full days only) ---
mtd_days = 21
kpi_mtd = kpi[(kpi['date'] >= '2026-09-01') & (kpi['date'] <= '2026-09-21') & (kpi['is_partial_day'] == 0)]
mtd_net = float(kpi_mtd['net_revenue'].sum())
mtd_exp = float(kpi_mtd['total_expense'].sum())
mtd_ot = float(kpi_mtd['ot_dollars'].sum())
mtd_cash = float(kpi_mtd['cash_collections'].sum())
mtd_board_imp = float(kpi_mtd['boarding_contribution_impact'].sum())
mtd_lwbs = int(kpi_mtd['lwbs_count'].sum())
mtd_lwbs_imp = float(kpi_mtd['lwbs_estimated_lost_contribution'].sum())
rev_mtd = rev[(rev['date'] >= '2026-09-01') & (rev['date'] <= '2026-09-21') & (rev['is_partial_day'] == 0)]
exp_mtd = exp[(exp['date'] >= '2026-09-01') & (exp['date'] <= '2026-09-21') & (exp['is_partial_day'] == 0)]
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

ph21 = exp[(exp['date'] == '2026-09-21') & (exp['category'] == 'pharmacy')].groupby('cost_center_id')['amount'].sum().sort_values(ascending=False)

s21_staff = staff[staff['shift_date'] == date(2026, 9, 21)]
shorts21 = s21_staff[s21_staff['actual_rn'] < s21_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
s22_staff = staff[staff['shift_date'] == date(2026, 9, 22)]
shorts22 = s22_staff[s22_staff['actual_rn'] < s22_staff['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
night_shorts21 = night21[night21['actual_rn'] < night21['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')

# prior KPI for narrative (Sun 20 Sep)
kpi20 = kpi[kpi['date'] == '2026-09-20'].iloc[0]
kpi14 = kpi[kpi['date'] == tmpl_str].iloc[0]

summary = {
    'net21': net21, 'exp21': exp21_tot, 'margin21': round(margin21, 1),
    'ot21': ot21_tot, 'cash21': cash21, 'labor_pct21': round(labor_pct, 2), 'den21': den21,
    'board_hrs_21': bh21_kpi, 'board_imp_21': bh21_kpi * BOARD_RATE, 'lwbs_21': lwbs21,
    'net22': net22, 'exp22': exp22_tot, 'ot22': ot22_tot,
    'board_hrs_22': bh_snap, 'board_imp_22': bh_snap * BOARD_RATE, 'lwbs_22': lwbs22,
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
    'ot21_by_cc': {k: round(v, 2) for k, v in sorted(ot21.items(), key=lambda x: -x[1])},
    'ot22_by_cc': {k: round(v, 2) for k, v in sorted(ot22.items(), key=lambda x: -x[1])},
    'ph21': {k: float(v) for k, v in ph21.items()},
    'ar': ar.to_dict(orient='records'),
    'agency21': float(exp[(exp['date'] == '2026-09-21') & (exp['category'] == 'agency')]['amount'].sum()),
    'shorts21': shorts21, 'shorts22': shorts22, 'night_shorts21': night_shorts21,
    'scale21': scale21,
    'arr14': arr14, 'arr21': arr21, 'pre22': pre22, 'morning_frac': morning_frac,
    'tmpl_str': tmpl_str,
    'bh21_choice': '100.0h — continuation from Sep 20 KPI 100.0h; ops still ~10 boarders / 41.2h residual overnight into Tuesday',
    'net20_ref': float(kpi20['net_revenue']),
    'margin20_ref': float(kpi20['operating_margin_pct']),
    'ot20_ref': float(kpi20['ot_dollars']),
    'cash20_ref': float(kpi20['cash_collections']),
    'net14_ref': float(kpi14['net_revenue']),
    'margin14_ref': float(kpi14['operating_margin_pct']),
    'opd_visits_21': opd_visits_21,
    'opd_visits_22_part': opd_visits_22_part,
    'ops_note': {
        'snapshot': '2026-09-22T07:00:00-05:00',
        'boarders': n_board,
        'board_hrs_snap': bh_snap,
        'board_imp_snap': bh_snap * BOARD_RATE,
        'longest_boarding_h': 8.0,
        'median_boarding_h': 3.6,
        'occ_pct': 85.4,
        'er_dtp_min': 40.0,
        'allocations': {'approved': 4, 'proposed': 4, 'alert_no_bed': 2, 'overridden': 0},
        'day_rn_gaps': ['Surgical -1', 'OPD Medicine -1'],
        'night_21_gaps': ['ER -1'],
        'clinics_open': True,
        'lwbs_21': lwbs21,
        'lwbs_22_partial': lwbs22,
        'opd_visits_21': opd_visits_21,
        'net21': round(net21, 2), 'exp21': round(exp21_tot, 2), 'margin21': round(margin21, 1),
        'ot21': round(ot21_tot, 2), 'cash21': round(cash21, 2),
        'mtd_margin': round(100.0 * (mtd_net - mtd_exp) / mtd_net, 1) if mtd_net else 0,
        'mtd_net': round(mtd_net, 2), 'mtd_exp': round(mtd_exp, 2),
    },
}

(FIN / '_brief_summary.json').write_text(json.dumps(summary, indent=2, default=float))

(FIN / 'SNAPSHOT_SYNC.md').write_text(f"""# Finance SNAPSHOT sync

**Ops SNAPSHOT:** `2026-09-22T07:00:00-05:00` America/Chicago  
**Finance advanced (this refresh):**
- **2026-09-21** closed as **full day** (`is_partial_day=0`) — was morning-only stub.
- **2026-09-22** morning **partial** through 07:00 (`is_partial_day=1`).
- **AR aging** `snapshot_date` → **2026-09-22**.
- Charts under `finance/charts/` refreshed.

**Method:** {tmpl_str} Monday revenue/expense template scaled to Mon 21 Sep ER+Casualty+OPD wait arrivals ({arr21} ≈ {arr14} on {tmpl_date.day} Sep × {scale21:.4f}); OT from staffing hours × **${OT_RATE:.0f}**. Closed Sep 21 boarding hours set to **{bh21_kpi}h** (continuation from Sep 20 KPI 100.0h; ops still ~10 boarders / 41.2h residual). Boarding contribution = boarded-hours × **EXAMPLE ${BOARD_RATE:.0f}**; LWBS × **EXAMPLE ${LWBS_RATE:.0f}** (encounters LWBS=**{lwbs21}** on 21 Sep). Tuesday partial scales closed Mon by pre-07 arrival share ({pre22}/{arr21}). Synthetic / de-identified only.

**Last full financial day for CFO briefs:** **21 Sep 2026**. Sep 22 partial is not annualizable. Clinics OPEN Tuesday.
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
print(f'Sep21 net ${net21:,.0f} exp ${exp21_tot:,.0f} margin {margin21:.1f}% OT ${ot21_tot:,.0f} cash ${cash21:,.0f}')
print(f'Sep22 partial net ${net22:,.0f} exp ${exp22_tot:,.0f} OT ${ot22_tot:,.0f}')
print(f'MTD net ${mtd_net:,.0f} vs bud ${mtd_bud_net:,.0f} ({100*(mtd_net/mtd_bud_net-1):+.1f}%)')
print(f'MTD exp ${mtd_exp:,.0f} vs bud ${mtd_bud_exp:,.0f} ({100*(mtd_exp/mtd_bud_exp-1):+.1f}%)')
print(f'MTD margin {100*(mtd_net-mtd_exp)/mtd_net:.1f}%')
print(f'Board snap {n_board} / {bh_snap:.1f}h → ${bh_snap*BOARD_RATE:,.0f}')
print(f'Top gaps: {top_gaps}')
print('den21', den21, 'mtd_den', mtd_den)
print('kpi flags', kpi[kpi.date.isin(['2026-09-21','2026-09-22'])][['date','is_partial_day','net_revenue','ot_dollars','boarding_hours','lwbs_count']].to_string())
print('DONE')
