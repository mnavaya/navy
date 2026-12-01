"""Advance finance SNAPSHOT to 2026-09-16 07:00: close Sep 15 full, add Sep 16 partial."""
from __future__ import annotations
import json
from pathlib import Path
from datetime import datetime, date
from zoneinfo import ZoneInfo
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

OUT = Path('/workspace/hospital-ops')
FIN = OUT / 'finance'
TZ = ZoneInfo('America/Chicago')
OT_RATE = 78.0
BOARD_RATE = 185.0  # EXAMPLE planning
LWBS_RATE = 420.0   # EXAMPLE planning
SNAP = datetime(2026, 9, 16, 7, 0, tzinfo=TZ)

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
    """ER + Casualty + OPD arrival counts from wait_times (task method)."""
    ds = d.isoformat()
    w = wait[wait['date'] == ds]
    return int(w['arrivals'].sum())


def day_arrivals_enc(d: date) -> int:
    s = pd.Timestamp(datetime(d.year, d.month, d.day, 0, 0, tzinfo=TZ))
    e = s + pd.Timedelta(days=1)
    return int(((enc['arrival_ts'] >= s) & (enc['arrival_ts'] < e)).sum())


def pre07_arrivals(d: date) -> int:
    s = pd.Timestamp(datetime(d.year, d.month, d.day, 0, 0, tzinfo=TZ))
    e = pd.Timestamp(datetime(d.year, d.month, d.day, 7, 0, tzinfo=TZ))
    # Prefer wait_times pre-07 for ER/Cas (OPD empty pre-07)
    ds = d.isoformat()
    w = wait[(wait['date'] == ds) & (wait['hour'] < 7)]
    if len(w):
        return int(w['arrivals'].sum())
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


# --- volumes: ER+Casualty+OPD via wait_times; Sep 8 Tuesday template for Sep 15 Tuesday ---
arr8 = day_arrivals_eco(date(2026, 9, 8))
arr14 = day_arrivals_eco(date(2026, 9, 14))
arr15 = day_arrivals_eco(date(2026, 9, 15))
pre15 = pre07_arrivals(date(2026, 9, 15))
pre16 = pre07_arrivals(date(2026, 9, 16))
scale15 = arr15 / arr8
print(f'Template Sep8 arrivals={arr8}, Sep15={arr15}, scale15={scale15:.4f}')
print(f'Sep14 arrivals={arr14}; pre07 Sep15={pre15}, Sep16={pre16}')

# Full-day Sep 15 OT (day+evening+night on shift_date 15)
ot15 = ot_by_cc(date(2026, 9, 15))
# Partial Sep 16 OT: overnight night 15 Sep + day shift 16 Sep known at 07:00
night15 = staff[(staff['shift_date'] == date(2026, 9, 15)) & (staff['shift'] == 'night')]
day16 = staff[(staff['shift_date'] == date(2026, 9, 16)) & (staff['shift'] == 'day')]
ot16 = ot_by_cc_for_rows(pd.concat([night15, day16], ignore_index=True))
print('OT15 full total', round(sum(ot15.values()), 2), ot15)
print('OT16 partial total', round(sum(ot16.values()), 2), ot16)

# Boarding hours closed Sep 15: continue KPI trend from Sep 14 (96.0) + modest step
# Ops residual hangover persisted; use 97.5 patient-hours for closed day continuity
bh15_kpi = 97.5
n_board, bh_snap = snap_board_hours()
# Prefer exact boarder hours from ops table if snap matches
if abs(bh_snap - 41.2) < 0.05:
    bh_snap = 41.2
print('board hrs Sep15 kpi_use', bh15_kpi, 'snap', n_board, round(bh_snap, 1))

lwbs15 = 2  # ops brief / task authoritative
lwbs16 = 0

# --- remove Sep 15 partial stub ---
rev = rev[rev['date'] != '2026-09-15'].copy()
exp = exp[exp['date'] != '2026-09-15'].copy()
kpi = kpi[kpi['date'] != '2026-09-15'].copy()

# --- build Sep 15 full from Sep 8 Tuesday template ---
rev8 = rev[rev['date'] == '2026-09-08'].copy()
exp8 = exp[exp['date'] == '2026-09-08'].copy()

money_cols = ['gross_charges', 'contractual_adjustments', 'charity_care', 'denials', 'net_revenue', 'cash_collections']
rev15 = rev8.copy()
rev15['date'] = '2026-09-15'
rev15['is_partial_day'] = 0
for c in money_cols:
    rev15[c] = (rev15[c] * scale15).round(2)
rev15['encounter_count'] = (rev15['encounter_count'] * scale15).round().astype(int)

exp15 = exp8.copy()
exp15['date'] = '2026-09-15'
exp15['is_partial_day'] = 0
exp15['amount'] = (exp15['amount'] * scale15).round(2)
if 'hours_if_labor' in exp15.columns:
    exp15['hours_if_labor'] = exp15['hours_if_labor'] * scale15

# replace ot_premium with staffing-based; agency $0
exp15 = exp15[exp15['category'] != 'ot_premium'].copy()
exp15.loc[exp15['category'] == 'agency', 'amount'] = 0.0
ot_rows = []
for cc, amt in sorted(ot15.items()):
    if amt <= 0:
        continue
    ot_rows.append({
        'date': '2026-09-15', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 0,
    })
exp15 = pd.concat([exp15, pd.DataFrame(ot_rows)], ignore_index=True)

net15 = float(rev15['net_revenue'].sum())
exp15_tot = float(exp15['amount'].sum())
ot15_tot = float(sum(ot15.values()))
cash15 = float(rev15['cash_collections'].sum())
den15 = float(rev15['denials'].sum())
labor_rn_tech = float(exp15[exp15['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct = 100.0 * labor_rn_tech / net15 if net15 else 0
margin15 = 100.0 * (net15 - exp15_tot) / net15 if net15 else 0
kpi15 = {
    'date': '2026-09-15', 'is_partial_day': 0,
    'net_revenue': round(net15, 2), 'total_expense': round(exp15_tot, 2),
    'operating_margin_pct': round(margin15, 1),
    'labor_as_pct_of_nps': round(labor_pct, 2),
    'ot_dollars': round(ot15_tot, 2),
    'boarding_hours': round(bh15_kpi, 1),
    'boarding_contribution_impact': round(bh15_kpi * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs15,
    'lwbs_estimated_lost_contribution': round(lwbs15 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash15, 2),
}

# --- Sep 16 partial: scale closed Sep 15 by pre-07 share of closed day volumes ---
# Prior method: morning_frac = pre_new / arr_closed
morning_frac = pre16 / arr15
print('morning_frac', morning_frac)

rev16 = rev15.copy()
rev16['date'] = '2026-09-16'
rev16['is_partial_day'] = 1
for c in money_cols:
    rev16[c] = (rev16[c] * morning_frac).round(2)
rev16['encounter_count'] = (rev16['encounter_count'] * morning_frac).round().astype(int)

exp16 = exp15.copy()
exp16['date'] = '2026-09-16'
exp16['is_partial_day'] = 1
exp16['amount'] = (exp16['amount'] * morning_frac).round(2)
if 'hours_if_labor' in exp16.columns:
    exp16['hours_if_labor'] = exp16['hours_if_labor'] * morning_frac
exp16 = exp16[exp16['category'] != 'ot_premium'].copy()
ot16_rows = []
for cc, amt in sorted(ot16.items()):
    if amt <= 0:
        continue
    ot16_rows.append({
        'date': '2026-09-16', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 1,
    })
exp16 = pd.concat([exp16, pd.DataFrame(ot16_rows)], ignore_index=True)

net16 = float(rev16['net_revenue'].sum())
exp16_tot = float(exp16['amount'].sum())
ot16_tot = float(sum(ot16.values()))
cash16 = float(rev16['cash_collections'].sum())
labor16 = float(exp16[exp16['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct16 = 100.0 * labor16 / net16 if net16 else 0
margin16 = 100.0 * (net16 - exp16_tot) / net16 if net16 else 0
kpi16 = {
    'date': '2026-09-16', 'is_partial_day': 1,
    'net_revenue': round(net16, 2), 'total_expense': round(exp16_tot, 2),
    'operating_margin_pct': round(margin16, 1),
    'labor_as_pct_of_nps': round(labor_pct16, 2),
    'ot_dollars': round(ot16_tot, 2),
    'boarding_hours': round(bh_snap, 1),
    'boarding_contribution_impact': round(bh_snap * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs16,
    'lwbs_estimated_lost_contribution': 0.0,
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash16, 2),
}

rev = pd.concat([rev, rev15, rev16], ignore_index=True)
exp = pd.concat([exp, exp15, exp16], ignore_index=True)
kpi = pd.concat([kpi, pd.DataFrame([kpi15, kpi16])], ignore_index=True)

# AR aging → 2026-09-16 (small synthetic drift)
ar = ar.copy()
ar['snapshot_date'] = '2026-09-16'
nudge = {
    'medicaid': {'d61_90': 2500, 'total_ar': 2500, 'days_in_ar': 0.1},
    'self_pay': {'d90_plus': 1200, 'total_ar': 1200, 'days_in_ar': 0.1},
    'commercial': {'current_0_30': 6000, 'total_ar': 6000, 'days_in_ar': -0.1},
    'medicare': {'current_0_30': 3000, 'total_ar': 3000, 'days_in_ar': 0.0},
}
for payer, deltas in nudge.items():
    m = ar['payer_class'] == payer
    for k, v in deltas.items():
        ar.loc[m, k] = ar.loc[m, k] + v

rev.to_csv(FIN / 'revenue_daily.csv', index=False)
exp.to_csv(FIN / 'expense_daily.csv', index=False)
kpi.to_csv(FIN / 'finance_kpis.csv', index=False)
ar.to_csv(FIN / 'ar_aging.csv', index=False)

# --- MTD through Sep 15 (full days only) ---
mtd_days = 15
kpi_mtd = kpi[(kpi['date'] >= '2026-09-01') & (kpi['date'] <= '2026-09-15') & (kpi['is_partial_day'] == 0)]
mtd_net = float(kpi_mtd['net_revenue'].sum())
mtd_exp = float(kpi_mtd['total_expense'].sum())
mtd_ot = float(kpi_mtd['ot_dollars'].sum())
mtd_cash = float(kpi_mtd['cash_collections'].sum())
mtd_board_imp = float(kpi_mtd['boarding_contribution_impact'].sum())
mtd_lwbs = int(kpi_mtd['lwbs_count'].sum())
mtd_lwbs_imp = float(kpi_mtd['lwbs_estimated_lost_contribution'].sum())
rev_mtd = rev[(rev['date'] >= '2026-09-01') & (rev['date'] <= '2026-09-15') & (rev['is_partial_day'] == 0)]
exp_mtd = exp[(exp['date'] >= '2026-09-01') & (exp['date'] <= '2026-09-15') & (exp['is_partial_day'] == 0)]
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

ph15 = exp[(exp['date'] == '2026-09-15') & (exp['category'] == 'pharmacy')].groupby('cost_center_id')['amount'].sum().sort_values(ascending=False)

s15 = staff[staff['shift_date'] == date(2026, 9, 15)]
shorts15 = s15[s15['actual_rn'] < s15['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
s16 = staff[staff['shift_date'] == date(2026, 9, 16)]
shorts16 = s16[s16['actual_rn'] < s16['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')

# also night short on 15 for narrative
night_shorts15 = night15[night15['actual_rn'] < night15['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')

summary = {
    'net15': net15, 'exp15': exp15_tot, 'margin15': round(margin15, 1),
    'ot15': ot15_tot, 'cash15': cash15, 'labor_pct15': round(labor_pct, 2), 'den15': den15,
    'board_hrs_15': bh15_kpi, 'board_imp_15': bh15_kpi * BOARD_RATE, 'lwbs_15': lwbs15,
    'net16': net16, 'exp16': exp16_tot, 'ot16': ot16_tot,
    'board_hrs_16': bh_snap, 'board_imp_16': bh_snap * BOARD_RATE, 'lwbs_16': lwbs16,
    'n_board_snap': n_board,
    'mtd_net': mtd_net, 'mtd_exp': mtd_exp, 'mtd_ot': mtd_ot, 'mtd_cash': mtd_cash,
    'mtd_board_imp': mtd_board_imp, 'mtd_lwbs': mtd_lwbs, 'mtd_lwbs_imp': mtd_lwbs_imp,
    'mtd_den': mtd_den,
    'daily_bud_net': daily_bud_net, 'daily_bud_exp': daily_bud_exp,
    'mtd_bud_net': mtd_bud_net, 'mtd_bud_exp': mtd_bud_exp,
    'mtd_days': mtd_days,
    'gaps': top_gaps,
    'cc_mtd': {k: cc_mtd[k] for k in top_gaps if k in cc_mtd},
    'ot15_by_cc': {k: round(v, 2) for k, v in sorted(ot15.items(), key=lambda x: -x[1])},
    'ot16_by_cc': {k: round(v, 2) for k, v in sorted(ot16.items(), key=lambda x: -x[1])},
    'ph15': {k: float(v) for k, v in ph15.items()},
    'ar': ar.to_dict(orient='records'),
    'agency15': float(exp[(exp['date'] == '2026-09-15') & (exp['category'] == 'agency')]['amount'].sum()),
    'shorts15': shorts15, 'shorts16': shorts16, 'night_shorts15': night_shorts15,
    'scale15': scale15,
    'arr8': arr8, 'arr15': arr15, 'pre16': pre16, 'morning_frac': morning_frac,
}

(FIN / '_brief_summary.json').write_text(json.dumps(summary, indent=2, default=float))

(FIN / 'SNAPSHOT_SYNC.md').write_text(f"""# Finance SNAPSHOT sync

**Ops SNAPSHOT:** `2026-09-16T07:00:00-05:00` America/Chicago  
**Finance advanced (this refresh):**
- **2026-09-15** closed as **full day** (`is_partial_day=0`) — was morning-only stub.
- **2026-09-16** morning **partial** through 07:00 (`is_partial_day=1`).
- **AR aging** `snapshot_date` → **2026-09-16**.
- Charts under `finance/charts/` refreshed.

**Method:** Sep 8 Tuesday revenue/expense template scaled to Tue 15 Sep ER+Casualty+OPD wait arrivals ({arr15} ≈ {arr8} on 8 Sep × {scale15:.4f}); OT from staffing hours × **${OT_RATE:.0f}**. Boarding contribution = boarded-hours × **EXAMPLE ${BOARD_RATE:.0f}**; LWBS × **EXAMPLE ${LWBS_RATE:.0f}** (ops brief LWBS=2 on 15 Sep). Wednesday partial scales closed Tue by pre-07 arrival share ({pre16}/{arr15}). Synthetic / de-identified only.

**Last full financial day for CFO briefs:** **15 Sep 2026**. Sep 16 partial is not annualizable.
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
print(f'Sep15 net ${net15:,.0f} exp ${exp15_tot:,.0f} margin {margin15:.1f}% OT ${ot15_tot:,.0f} cash ${cash15:,.0f}')
print(f'Sep16 partial net ${net16:,.0f} exp ${exp16_tot:,.0f} OT ${ot16_tot:,.0f}')
print(f'MTD net ${mtd_net:,.0f} vs bud ${mtd_bud_net:,.0f} ({100*(mtd_net/mtd_bud_net-1):+.1f}%)')
print(f'MTD exp ${mtd_exp:,.0f} vs bud ${mtd_bud_exp:,.0f} ({100*(mtd_exp/mtd_bud_exp-1):+.1f}%)')
print(f'MTD margin {100*(mtd_net-mtd_exp)/mtd_net:.1f}%')
print(f'Board snap {n_board} / {bh_snap:.1f}h → ${bh_snap*BOARD_RATE:,.0f}')
print(f'Top gaps: {top_gaps}')
print('den15', den15, 'mtd_den', mtd_den)
print('kpi flags', kpi[kpi.date.isin(['2026-09-15','2026-09-16'])][['date','is_partial_day','net_revenue','ot_dollars','boarding_hours','lwbs_count']].to_string())
print('DONE')
