"""Advance finance SNAPSHOT to 2026-09-18 07:00: close Sep 17 full, add Sep 18 partial."""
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
SNAP = datetime(2026, 9, 18, 7, 0, tzinfo=TZ)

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


# --- volumes: Sep 10 Thursday template for Sep 17 Thursday ---
arr10 = day_arrivals_eco(date(2026, 9, 10))
arr16 = day_arrivals_eco(date(2026, 9, 16))
arr17 = day_arrivals_eco(date(2026, 9, 17))
pre17 = pre07_arrivals(date(2026, 9, 17))
pre18 = pre07_arrivals(date(2026, 9, 18))
scale17 = arr17 / arr10
print(f'Template Sep10 arrivals={arr10}, Sep17={arr17}, scale17={scale17:.4f}')
print(f'Sep16 arrivals={arr16}; pre07 Sep17={pre17}, Sep18={pre18}')

# Full-day Sep 17 OT (day+evening+night on shift_date 17)
ot17 = ot_by_cc(date(2026, 9, 17))
# Partial Sep 18 OT: overnight night 17 Sep + day shift 18 Sep known at 07:00
night17 = staff[(staff['shift_date'] == date(2026, 9, 17)) & (staff['shift'] == 'night')]
day18 = staff[(staff['shift_date'] == date(2026, 9, 18)) & (staff['shift'] == 'day')]
ot18 = ot_by_cc_for_rows(pd.concat([night17, day18], ignore_index=True))
print('OT17 full total', round(sum(ot17.values()), 2), ot17)
print('OT18 partial total', round(sum(ot18.values()), 2), ot18)

# Boarding hours closed Sep 17: continue KPI residual from Sep 16 (99.0h).
# Ops still shows ~10 boarders / similar overnight residual → use 99.5h (mid of ~99–100).
bh17_kpi = 99.5
n_board, bh_snap = snap_board_hours()
if abs(bh_snap - 41.2) < 0.05:
    bh_snap = 41.2
print('board hrs Sep17 kpi_use', bh17_kpi, 'snap', n_board, round(bh_snap, 1))

lwbs17 = 2  # ops brief authoritative (17 Sep closed)
lwbs18 = 0  # partial morning window (ops brief)

# --- remove Sep 17 partial stub ---
rev = rev[rev['date'] != '2026-09-17'].copy()
exp = exp[exp['date'] != '2026-09-17'].copy()
kpi = kpi[kpi['date'] != '2026-09-17'].copy()

# --- build Sep 17 full from Sep 10 Thursday template ---
rev10 = rev[rev['date'] == '2026-09-10'].copy()
exp10 = exp[exp['date'] == '2026-09-10'].copy()

money_cols = ['gross_charges', 'contractual_adjustments', 'charity_care', 'denials', 'net_revenue', 'cash_collections']
rev17 = rev10.copy()
rev17['date'] = '2026-09-17'
rev17['is_partial_day'] = 0
for c in money_cols:
    rev17[c] = (rev17[c] * scale17).round(2)
rev17['encounter_count'] = (rev17['encounter_count'] * scale17).round().astype(int)

exp17 = exp10.copy()
exp17['date'] = '2026-09-17'
exp17['is_partial_day'] = 0
exp17['amount'] = (exp17['amount'] * scale17).round(2)
if 'hours_if_labor' in exp17.columns:
    exp17['hours_if_labor'] = exp17['hours_if_labor'] * scale17

# replace ot_premium with staffing-based; agency $0
exp17 = exp17[exp17['category'] != 'ot_premium'].copy()
exp17.loc[exp17['category'] == 'agency', 'amount'] = 0.0
ot_rows = []
for cc, amt in sorted(ot17.items()):
    if amt <= 0:
        continue
    ot_rows.append({
        'date': '2026-09-17', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 0,
    })
exp17 = pd.concat([exp17, pd.DataFrame(ot_rows)], ignore_index=True)

net17 = float(rev17['net_revenue'].sum())
exp17_tot = float(exp17['amount'].sum())
ot17_tot = float(sum(ot17.values()))
cash17 = float(rev17['cash_collections'].sum())
den17 = float(rev17['denials'].sum())
labor_rn_tech = float(exp17[exp17['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct = 100.0 * labor_rn_tech / net17 if net17 else 0
margin17 = 100.0 * (net17 - exp17_tot) / net17 if net17 else 0
kpi17 = {
    'date': '2026-09-17', 'is_partial_day': 0,
    'net_revenue': round(net17, 2), 'total_expense': round(exp17_tot, 2),
    'operating_margin_pct': round(margin17, 1),
    'labor_as_pct_of_nps': round(labor_pct, 2),
    'ot_dollars': round(ot17_tot, 2),
    'boarding_hours': round(bh17_kpi, 1),
    'boarding_contribution_impact': round(bh17_kpi * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs17,
    'lwbs_estimated_lost_contribution': round(lwbs17 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash17, 2),
}

# --- Sep 18 partial: scale closed Sep 17 by pre-07 share of closed day volumes ---
morning_frac = pre18 / arr17
print('morning_frac', morning_frac)

rev18 = rev17.copy()
rev18['date'] = '2026-09-18'
rev18['is_partial_day'] = 1
for c in money_cols:
    rev18[c] = (rev18[c] * morning_frac).round(2)
rev18['encounter_count'] = (rev18['encounter_count'] * morning_frac).round().astype(int)

exp18 = exp17.copy()
exp18['date'] = '2026-09-18'
exp18['is_partial_day'] = 1
exp18['amount'] = (exp18['amount'] * morning_frac).round(2)
if 'hours_if_labor' in exp18.columns:
    exp18['hours_if_labor'] = exp18['hours_if_labor'] * morning_frac
exp18 = exp18[exp18['category'] != 'ot_premium'].copy()
ot18_rows = []
for cc, amt in sorted(ot18.items()):
    if amt <= 0:
        continue
    ot18_rows.append({
        'date': '2026-09-18', 'cost_center_id': cc, 'category': 'ot_premium',
        'amount': round(amt, 2), 'hours_if_labor': round(amt / OT_RATE, 2), 'is_partial_day': 1,
    })
exp18 = pd.concat([exp18, pd.DataFrame(ot18_rows)], ignore_index=True)

net18 = float(rev18['net_revenue'].sum())
exp18_tot = float(exp18['amount'].sum())
ot18_tot = float(sum(ot18.values()))
cash18 = float(rev18['cash_collections'].sum())
labor18 = float(exp18[exp18['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
labor_pct18 = 100.0 * labor18 / net18 if net18 else 0
margin18 = 100.0 * (net18 - exp18_tot) / net18 if net18 else 0
kpi18 = {
    'date': '2026-09-18', 'is_partial_day': 1,
    'net_revenue': round(net18, 2), 'total_expense': round(exp18_tot, 2),
    'operating_margin_pct': round(margin18, 1),
    'labor_as_pct_of_nps': round(labor_pct18, 2),
    'ot_dollars': round(ot18_tot, 2),
    'boarding_hours': round(bh_snap, 1),
    'boarding_contribution_impact': round(bh_snap * BOARD_RATE, 1),
    'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
    'lwbs_count': lwbs18,
    'lwbs_estimated_lost_contribution': round(lwbs18 * LWBS_RATE, 1),
    'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
    'cash_collections': round(cash18, 2),
}

rev = pd.concat([rev, rev17, rev18], ignore_index=True)
exp = pd.concat([exp, exp17, exp18], ignore_index=True)
kpi = pd.concat([kpi, pd.DataFrame([kpi17, kpi18])], ignore_index=True)

# AR aging → 2026-09-18 (small synthetic drift)
ar = ar.copy()
ar['snapshot_date'] = '2026-09-18'
nudge = {
    'medicaid': {'d61_90': 2200, 'total_ar': 2200, 'days_in_ar': 0.1},
    'self_pay': {'d90_plus': 1200, 'total_ar': 1200, 'days_in_ar': 0.1},
    'commercial': {'current_0_30': 4800, 'total_ar': 4800, 'days_in_ar': -0.1},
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

# --- MTD through Sep 17 (full days only) ---
mtd_days = 17
kpi_mtd = kpi[(kpi['date'] >= '2026-09-01') & (kpi['date'] <= '2026-09-17') & (kpi['is_partial_day'] == 0)]
mtd_net = float(kpi_mtd['net_revenue'].sum())
mtd_exp = float(kpi_mtd['total_expense'].sum())
mtd_ot = float(kpi_mtd['ot_dollars'].sum())
mtd_cash = float(kpi_mtd['cash_collections'].sum())
mtd_board_imp = float(kpi_mtd['boarding_contribution_impact'].sum())
mtd_lwbs = int(kpi_mtd['lwbs_count'].sum())
mtd_lwbs_imp = float(kpi_mtd['lwbs_estimated_lost_contribution'].sum())
rev_mtd = rev[(rev['date'] >= '2026-09-01') & (rev['date'] <= '2026-09-17') & (rev['is_partial_day'] == 0)]
exp_mtd = exp[(exp['date'] >= '2026-09-01') & (exp['date'] <= '2026-09-17') & (exp['is_partial_day'] == 0)]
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

ph17 = exp[(exp['date'] == '2026-09-17') & (exp['category'] == 'pharmacy')].groupby('cost_center_id')['amount'].sum().sort_values(ascending=False)

s17 = staff[staff['shift_date'] == date(2026, 9, 17)]
shorts17 = s17[s17['actual_rn'] < s17['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
s18 = staff[staff['shift_date'] == date(2026, 9, 18)]
shorts18 = s18[s18['actual_rn'] < s18['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')
night_shorts17 = night17[night17['actual_rn'] < night17['budgeted_rn']][['shift', 'unit', 'budgeted_rn', 'actual_rn', 'hours_overtime', 'sick_calls']].to_dict('records')

summary = {
    'net17': net17, 'exp17': exp17_tot, 'margin17': round(margin17, 1),
    'ot17': ot17_tot, 'cash17': cash17, 'labor_pct17': round(labor_pct, 2), 'den17': den17,
    'board_hrs_17': bh17_kpi, 'board_imp_17': bh17_kpi * BOARD_RATE, 'lwbs_17': lwbs17,
    'net18': net18, 'exp18': exp18_tot, 'ot18': ot18_tot,
    'board_hrs_18': bh_snap, 'board_imp_18': bh_snap * BOARD_RATE, 'lwbs_18': lwbs18,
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
    'ot17_by_cc': {k: round(v, 2) for k, v in sorted(ot17.items(), key=lambda x: -x[1])},
    'ot18_by_cc': {k: round(v, 2) for k, v in sorted(ot18.items(), key=lambda x: -x[1])},
    'ph17': {k: float(v) for k, v in ph17.items()},
    'ar': ar.to_dict(orient='records'),
    'agency17': float(exp[(exp['date'] == '2026-09-17') & (exp['category'] == 'agency')]['amount'].sum()),
    'shorts17': shorts17, 'shorts18': shorts18, 'night_shorts17': night_shorts17,
    'scale17': scale17,
    'arr10': arr10, 'arr17': arr17, 'pre18': pre18, 'morning_frac': morning_frac,
    'bh17_choice': '99.5h — continuation from Sep 16 KPI 99.0h; ops still ~10 boarders / similar residual overnight',
    'ops_note': {
        'snapshot': '2026-09-18T07:00:00-05:00',
        'boarders': n_board,
        'board_hrs_snap': bh_snap,
        'board_imp_snap': bh_snap * BOARD_RATE,
        'longest_boarding_h': 8.0,
        'median_boarding_h': 3.6,
        'occ_pct': 85.4,
        'er_dtp_min': 40.0,
        'allocations': {'approved': 4, 'proposed': 4, 'alert_no_bed': 2, 'overridden': 0},
        'day_rn_gaps': ['MedSurg A', 'OPD Medicine'],
        'night_17_gap': 'Pediatrics -1',
        'clinics_open': True,
        'lwbs_17': lwbs17,
        'lwbs_18_partial': lwbs18,
        'opd_medicine_visits_17': 83,
        'net17': round(net17, 2), 'exp17': round(exp17_tot, 2), 'margin17': round(margin17, 1),
        'ot17': round(ot17_tot, 2), 'cash17': round(cash17, 2),
        'mtd_margin': round(100.0 * (mtd_net - mtd_exp) / mtd_net, 1) if mtd_net else 0,
        'mtd_net': round(mtd_net, 2), 'mtd_exp': round(mtd_exp, 2),
    },
}

(FIN / '_brief_summary.json').write_text(json.dumps(summary, indent=2, default=float))

(FIN / 'SNAPSHOT_SYNC.md').write_text(f"""# Finance SNAPSHOT sync

**Ops SNAPSHOT:** `2026-09-18T07:00:00-05:00` America/Chicago  
**Finance advanced (this refresh):**
- **2026-09-17** closed as **full day** (`is_partial_day=0`) — was morning-only stub.
- **2026-09-18** morning **partial** through 07:00 (`is_partial_day=1`).
- **AR aging** `snapshot_date` → **2026-09-18**.
- Charts under `finance/charts/` refreshed.

**Method:** Sep 10 Thursday revenue/expense template scaled to Thu 17 Sep ER+Casualty+OPD wait arrivals ({arr17} ≈ {arr10} on 10 Sep × {scale17:.4f}); OT from staffing hours × **${OT_RATE:.0f}**. Closed Sep 17 boarding hours set to **{bh17_kpi}h** (continuation from Sep 16 KPI 99.0h; ops still ~10 boarders / similar residual). Boarding contribution = boarded-hours × **EXAMPLE ${BOARD_RATE:.0f}**; LWBS × **EXAMPLE ${LWBS_RATE:.0f}** (ops brief LWBS=**2** on 17 Sep). Friday partial scales closed Thu by pre-07 arrival share ({pre18}/{arr17}). Synthetic / de-identified only.

**Last full financial day for CFO briefs:** **17 Sep 2026**. Sep 18 partial is not annualizable.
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
print(f'Sep17 net ${net17:,.0f} exp ${exp17_tot:,.0f} margin {margin17:.1f}% OT ${ot17_tot:,.0f} cash ${cash17:,.0f}')
print(f'Sep18 partial net ${net18:,.0f} exp ${exp18_tot:,.0f} OT ${ot18_tot:,.0f}')
print(f'MTD net ${mtd_net:,.0f} vs bud ${mtd_bud_net:,.0f} ({100*(mtd_net/mtd_bud_net-1):+.1f}%)')
print(f'MTD exp ${mtd_exp:,.0f} vs bud ${mtd_bud_exp:,.0f} ({100*(mtd_exp/mtd_bud_exp-1):+.1f}%)')
print(f'MTD margin {100*(mtd_net-mtd_exp)/mtd_net:.1f}%')
print(f'Board snap {n_board} / {bh_snap:.1f}h → ${bh_snap*BOARD_RATE:,.0f}')
print(f'Top gaps: {top_gaps}')
print('den17', den17, 'mtd_den', mtd_den)
print('kpi flags', kpi[kpi.date.isin(['2026-09-17','2026-09-18'])][['date','is_partial_day','net_revenue','ot_dollars','boarding_hours','lwbs_count']].to_string())
print('DONE')
