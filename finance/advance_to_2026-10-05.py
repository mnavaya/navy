"""Advance finance SNAPSHOT to 2026-10-05 07:00.
- Restate Oct 2-3 volume scaling: wait_times ER arrivals for 2-4 Oct are inflated by a
  synthetic-generator artifact (flagged in the 5 Oct ops brief), so rescale those closes on
  ED+Casualty encounter counts vs the same templates. OT (staffing), boarding, LWBS kept as booked.
- Close Oct 4 (Sun) full from Sep 27 Sunday template x ED+Casualty encounter ratio; clinics CLOSED.
- Add Oct 5 (Mon) partial through 07:00 from Sep 28 Monday template x pre-07 ED+Cas share; CC-OPD zero (no OPD arrivals yet).
"""
from __future__ import annotations
import json
from pathlib import Path
from datetime import datetime, date
from zoneinfo import ZoneInfo
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

OUT = Path('/workspace/hospital-ops'); FIN = OUT / 'finance'
TZ = ZoneInfo('America/Chicago')
OT_RATE, BOARD_RATE, LWBS_RATE = 78.0, 185.0, 420.0
SNAP = datetime(2026, 10, 5, 7, 0, tzinfo=TZ)
UNIT_TO_CC = {
    'ICU': 'CC-ICU', 'HDU/Stepdown': 'CC-HDU', 'Isolation': 'CC-ISO', 'Observation': 'CC-OBS',
    'Pediatrics': 'CC-PED', 'Cardiology/Telemetry': 'CC-CAR', 'Orthopedics': 'CC-ORT',
    'Surgical': 'CC-SUR', 'MedSurg A': 'CC-MSA', 'MedSurg B': 'CC-MSB', 'ER': 'CC-ER',
    'Casualty': 'CC-CAS', 'OPD Medicine': 'CC-OPD', 'OPD Surgery': 'CC-SUR',
    'OPD Pediatrics': 'CC-PED', 'OPD Orthopedics': 'CC-ORT', 'OPD Cardiology': 'CC-CAR',
}
MONEY = ['gross_charges', 'contractual_adjustments', 'charity_care', 'denials', 'net_revenue', 'cash_collections']

rev = pd.read_csv(FIN / 'revenue_daily.csv'); exp = pd.read_csv(FIN / 'expense_daily.csv')
kpi = pd.read_csv(FIN / 'finance_kpis.csv'); ar = pd.read_csv(FIN / 'ar_aging.csv')
bud = pd.read_csv(FIN / 'budget_monthly.csv')
staff = pd.read_csv(OUT / 'staffing.csv'); staff['shift_date'] = pd.to_datetime(staff['shift_date']).dt.date
med = pd.read_csv(OUT / 'medications.csv')
enc = pd.read_csv(OUT / 'patients_encounters.csv')
for c in ['arrival_ts', 'boarding_start_ts']:
    enc[c] = pd.to_datetime(enc[c], format='mixed', utc=True).dt.tz_convert(TZ)
enc['d'] = enc['arrival_ts'].dt.strftime('%Y-%m-%d'); enc['h'] = enc['arrival_ts'].dt.hour
edc = enc[enc['encounter_type'].isin(['ed_visit', 'casualty_visit'])]

def edc_count(ds, pre07=False):
    x = edc[edc['d'] == ds]
    return int((x['h'] < 7).sum()) if pre07 else len(x)

def ot_rows(sub):
    out = {}
    for _, r in sub.iterrows():
        cc = UNIT_TO_CC.get(r['unit'])
        if cc: out[cc] = out.get(cc, 0.0) + float(r['hours_overtime']) * OT_RATE
    return out

def kpi_row(ds, partial, r, e, ot, bh, lwbs):
    net = float(r['net_revenue'].sum()); tot = float(e['amount'].sum())
    lab = float(e[e['category'].isin(['labor_rn', 'labor_tech'])]['amount'].sum())
    return {'date': ds, 'is_partial_day': partial, 'net_revenue': round(net, 2), 'total_expense': round(tot, 2),
            'operating_margin_pct': round(100 * (net - tot) / net, 1) if net else 0,
            'labor_as_pct_of_nps': round(100 * lab / net, 2) if net else 0,
            'ot_dollars': round(ot, 2), 'boarding_hours': round(bh, 1),
            'boarding_contribution_impact': round(bh * BOARD_RATE, 1),
            'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
            'lwbs_count': lwbs, 'lwbs_estimated_lost_contribution': round(lwbs * LWBS_RATE, 1),
            'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
            'cash_collections': round(float(r['cash_collections'].sum()), 2)}

# ---------- 1. Restate Oct 2 and Oct 3 ----------
restate = {}
for ds, tmpl in [('2026-10-02', '2026-09-25'), ('2026-10-03', '2026-09-26')]:
    old_scale = rev[rev['date'] == ds]['gross_charges'].sum() / rev[rev['date'] == tmpl]['gross_charges'].sum()
    new_scale = edc_count(ds) / edc_count(tmpl)
    f = new_scale / old_scale
    old_k = kpi[kpi['date'] == ds].iloc[0].to_dict()
    m = rev['date'] == ds
    for c in MONEY: rev.loc[m, c] = (rev.loc[m, c] * f).round(2)
    rev.loc[m, 'encounter_count'] = (rev.loc[m, 'encounter_count'] * f).round().astype(int)
    me = (exp['date'] == ds) & (exp['category'] != 'ot_premium')
    exp.loc[me, 'amount'] = (exp.loc[me, 'amount'] * f).round(2)
    exp.loc[me, 'hours_if_labor'] = exp.loc[me, 'hours_if_labor'] * f
    new = kpi_row(ds, 0, rev[rev['date'] == ds], exp[exp['date'] == ds], old_k['ot_dollars'],
                  old_k['boarding_hours'], int(old_k['lwbs_count']))
    kpi = kpi[kpi['date'] != ds]
    kpi = pd.concat([kpi, pd.DataFrame([new])], ignore_index=True)
    restate[ds] = {'template': tmpl, 'old_scale': round(old_scale, 4), 'new_scale': round(new_scale, 4),
                   'old_net': old_k['net_revenue'], 'new_net': new['net_revenue'],
                   'old_exp': old_k['total_expense'], 'new_exp': new['total_expense'],
                   'old_margin': old_k['operating_margin_pct'], 'new_margin': new['operating_margin_pct'],
                   'old_cash': old_k['cash_collections'], 'new_cash': new['cash_collections']}

# ---------- 2. Close Oct 4 (Sunday) ----------
rev = rev[rev['date'] != '2026-10-04']; exp = exp[exp['date'] != '2026-10-04']; kpi = kpi[kpi['date'] != '2026-10-04']
T4 = '2026-09-27'
scale04 = edc_count('2026-10-04') / edc_count(T4)
ot04 = ot_rows(staff[staff['shift_date'] == date(2026, 10, 4)])
r4 = rev[rev['date'] == T4].copy(); r4['date'] = '2026-10-04'; r4['is_partial_day'] = 0
for c in MONEY: r4[c] = (r4[c] * scale04).round(2)
r4['encounter_count'] = (r4['encounter_count'] * scale04).round().astype(int)
e4 = exp[(exp['date'] == T4) & (exp['category'] != 'ot_premium')].copy(); e4['date'] = '2026-10-04'; e4['is_partial_day'] = 0
e4['amount'] = (e4['amount'] * scale04).round(2); e4['hours_if_labor'] = e4['hours_if_labor'] * scale04
e4.loc[e4['category'] == 'agency', 'amount'] = 0.0
e4 = pd.concat([e4, pd.DataFrame([{'date': '2026-10-04', 'cost_center_id': cc, 'category': 'ot_premium',
     'amount': round(a, 2), 'hours_if_labor': round(a / OT_RATE, 2), 'is_partial_day': 0} for cc, a in sorted(ot04.items()) if a > 0])], ignore_index=True)
day04 = enc[enc['d'] == '2026-10-04']
lwbs04 = int((day04['current_status'] == 'left_without_being_seen').sum())
bh04 = 100.0  # continuation convention (closed-day boarding KPI); hourly ER boarding history artifact-inflated
k4 = kpi_row('2026-10-04', 0, r4, e4, sum(ot04.values()), bh04, lwbs04)

# ---------- 3. Oct 5 (Monday) partial ----------
T5 = '2026-09-28'
frac05 = edc_count('2026-10-05', pre07=True) / edc_count(T5)
night04 = staff[(staff['shift_date'] == date(2026, 10, 4)) & (staff['shift'] == 'night')]
day05 = staff[(staff['shift_date'] == date(2026, 10, 5)) & (staff['shift'] == 'day')]
ot05 = ot_rows(pd.concat([night04, day05]))
r5 = rev[rev['date'] == T5].copy(); r5['date'] = '2026-10-05'; r5['is_partial_day'] = 1
for c in MONEY: r5[c] = (r5[c] * frac05).round(2)
r5['encounter_count'] = (r5['encounter_count'] * frac05).round().astype(int)
mo = r5['cost_center_id'] == 'CC-OPD'
for c in MONEY: r5.loc[mo, c] = 0.0
r5.loc[mo, 'encounter_count'] = 0
e5 = exp[(exp['date'] == T5) & (exp['category'] != 'ot_premium')].copy(); e5['date'] = '2026-10-05'; e5['is_partial_day'] = 1
e5['amount'] = (e5['amount'] * frac05).round(2); e5['hours_if_labor'] = e5['hours_if_labor'] * frac05
e5.loc[e5['category'] == 'agency', 'amount'] = 0.0
e5 = pd.concat([e5, pd.DataFrame([{'date': '2026-10-05', 'cost_center_id': cc, 'category': 'ot_premium',
     'amount': round(a, 2), 'hours_if_labor': round(a / OT_RATE, 2), 'is_partial_day': 1} for cc, a in sorted(ot05.items()) if a > 0])], ignore_index=True)
wb = enc[(enc['current_status'] == 'waiting_for_bed') & (enc['boarding_start_ts'] <= pd.Timestamp(SNAP))]
n_board = len(wb); bh_snap = float(((pd.Timestamp(SNAP) - wb['boarding_start_ts']).dt.total_seconds() / 3600).sum())
lwbs05 = int((enc[(enc['d'] == '2026-10-05') & (enc['h'] < 7)]['current_status'] == 'left_without_being_seen').sum())
k5 = kpi_row('2026-10-05', 1, r5, e5, sum(ot05.values()), bh_snap, lwbs05)

rev = pd.concat([rev, r4, r5], ignore_index=True).sort_values(['date', 'cost_center_id', 'payer_class'], kind='stable')
exp = pd.concat([exp, e4, e5], ignore_index=True).sort_values(['date', 'cost_center_id', 'category'], kind='stable')
kpi = pd.concat([kpi, pd.DataFrame([k4, k5])], ignore_index=True).sort_values('date')

# AR aging -> 2026-10-05 (small synthetic drift, Monday: commercial posts)
ar['snapshot_date'] = '2026-10-05'
for payer, deltas in {'medicaid': {'d61_90': 900, 'total_ar': 900, 'days_in_ar': 0.1},
                      'self_pay': {'d90_plus': 400, 'total_ar': 400, 'days_in_ar': 0.1},
                      'commercial': {'current_0_30': -1500, 'total_ar': -1500, 'days_in_ar': -0.1},
                      'medicare': {'current_0_30': 600, 'total_ar': 600, 'days_in_ar': 0.0}}.items():
    m = ar['payer_class'] == payer
    for k_, v in deltas.items(): ar.loc[m, k_] = ar.loc[m, k_] + v

rev.to_csv(FIN / 'revenue_daily.csv', index=False); exp.to_csv(FIN / 'expense_daily.csv', index=False)
kpi.to_csv(FIN / 'finance_kpis.csv', index=False); ar.to_csv(FIN / 'ar_aging.csv', index=False)

# ---------- MTD 1-4 Oct ----------
MD = 4; DIM = 31
km = kpi[(kpi['date'] >= '2026-10-01') & (kpi['date'] <= '2026-10-04') & (kpi['is_partial_day'] == 0)]
rm = rev[(rev['date'] >= '2026-10-01') & (rev['date'] <= '2026-10-04') & (rev['is_partial_day'] == 0)]
em = exp[(exp['date'] >= '2026-10-01') & (exp['date'] <= '2026-10-04') & (exp['is_partial_day'] == 0)]
ob = bud[bud['month'] == '2026-10']
bn, be = float(ob['budget_net_revenue'].sum()), float(ob['budget_total_expense'].sum())
gaps = {}
for _, row in ob.iterrows():
    cc = row['cost_center_id']
    n = float(rm[rm['cost_center_id'] == cc]['net_revenue'].sum()); e_ = float(em[em['cost_center_id'] == cc]['amount'].sum())
    gaps[cc] = {'net': n, 'exp': e_, 'gap': (n - e_) - (row['budget_net_revenue'] - row['budget_total_expense']) * MD / DIM}
mtd_net, mtd_exp = float(km['net_revenue'].sum()), float(km['total_expense'].sum())
e4d = e4.groupby('category')['amount'].sum().to_dict()
summary = {
    'restate': restate, 'scale04': scale04, 'frac05': frac05,
    'k4': k4, 'k5': k5, 'den04': float(r4['denials'].sum()),
    'ot04_by_cc': dict(sorted({k_: round(v, 2) for k_, v in ot04.items()}.items(), key=lambda x: -x[1])),
    'ot05_by_cc': dict(sorted({k_: round(v, 2) for k_, v in ot05.items()}.items(), key=lambda x: -x[1])),
    'exp04_by_cat': e4d,
    'ph04': e4[e4['category'] == 'pharmacy'].groupby('cost_center_id')['amount'].sum().sort_values(ascending=False).to_dict(),
    'n_board': n_board, 'bh_snap': bh_snap,
    'mtd': {'days': MD, 'net': mtd_net, 'exp': mtd_exp, 'margin': round(100 * (mtd_net - mtd_exp) / mtd_net, 1),
            'ot': float(km['ot_dollars'].sum()), 'cash': float(km['cash_collections'].sum()),
            'board_imp': float(km['boarding_contribution_impact'].sum()), 'lwbs': int(km['lwbs_count'].sum()),
            'lwbs_imp': float(km['lwbs_estimated_lost_contribution'].sum()), 'den': float(rm['denials'].sum()),
            'bud_net': bn * MD / DIM, 'bud_exp': be * MD / DIM, 'daily_bud_net': bn / DIM, 'daily_bud_exp': be / DIM},
    'gaps': dict(sorted(gaps.items(), key=lambda x: x[1]['gap'])),
    'ar': ar.to_dict(orient='records'),
    'kpi_oct': kpi[kpi['date'] >= '2026-09-27'].to_dict(orient='records'),
}
(FIN / '_brief_summary.json').write_text(json.dumps(summary, indent=2, default=float))

r2, r3 = restate['2026-10-02'], restate['2026-10-03']
(FIN / 'SNAPSHOT_SYNC.md').write_text(f"""# Finance SNAPSHOT sync

**Ops SNAPSHOT:** `2026-10-05T07:00:00-05:00` America/Chicago  
**Finance advanced (this refresh):**
- **Restated 2 Oct and 3 Oct closes.** The 5 Oct ops brief flagged that `wait_times` ER arrivals for 2–4 Oct are inflated by a synthetic-generator artifact (in-bed patients counted as recent ER arrivals). Those closes had been scaled on wait arrivals. Rescaled on **ED+Casualty encounter counts** vs the same templates: 2 Oct scale {r2['old_scale']} → {r2['new_scale']} (net ${r2['old_net']:,.0f} → ${r2['new_net']:,.0f}); 3 Oct scale {r3['old_scale']} → {r3['new_scale']} (net ${r3['old_net']:,.0f} → ${r3['new_net']:,.0f}). OT (from staffing), boarding hours, and LWBS kept as booked.
- **2026-10-04** closed as **full day** (`is_partial_day=0`) from Sep 27 Sunday template × ED+Cas encounters ({edc_count('2026-10-04')}/{edc_count(T4)} = {scale04:.4f}); clinics CLOSED; OT from staffing × $78; agency $0; boarding 100.0h (continuation convention); LWBS {lwbs04} from encounters.
- **2026-10-05** Monday morning **partial** through 07:00 (`is_partial_day=1`) from Sep 28 Monday template × pre-07 ED+Cas share ({edc_count('2026-10-05', True)}/{edc_count(T5)}); CC-OPD zero (clinics open today but no OPD arrivals by 07:00). Boarders at snap {n_board} / {bh_snap:.1f}h.
- **AR aging** `snapshot_date` → **2026-10-05**. Budget interim 2026-10 (Sep carry-forward) unchanged.

**Last full financial day:** **4 Oct 2026**. Primary MTD **1–4 Oct (4/31)**. Boarding × **EXAMPLE $185/h**, LWBS × **EXAMPLE $420** — planning assumptions, not billed revenue. Synthetic / de-identified only.
""")

charts = FIN / 'charts'; charts.mkdir(exist_ok=True)
k = kpi[kpi['is_partial_day'] == 0].tail(14).copy(); k['date'] = pd.to_datetime(k['date'])
fig, ax = plt.subplots(figsize=(8, 3.2))
ax.plot(k['date'], k['net_revenue'] / 1e6, marker='o', label='Net revenue'); ax.plot(k['date'], k['total_expense'] / 1e6, marker='o', label='Total expense')
ax.set_ylabel('$ millions'); ax.set_title('RGH net revenue vs expense (full days; 2–3 Oct restated)'); ax.legend(); ax.grid(True, alpha=0.3); fig.tight_layout(); fig.savefig(charts / 'net_revenue_vs_expense.png', dpi=120); plt.close()
fig, ax = plt.subplots(figsize=(8, 3.2))
ax.bar(k['date'].dt.strftime('%m-%d'), k['ot_dollars'], color='#c0392b'); ax.set_ylabel('OT $'); ax.set_title('Labor OT dollars (full days)'); ax.tick_params(axis='x', rotation=45); fig.tight_layout(); fig.savefig(charts / 'labor_ot_dollars.png', dpi=120); plt.close()
fig, ax = plt.subplots(figsize=(8, 3.2))
ax.bar(k['date'].dt.strftime('%m-%d'), k['boarding_contribution_impact'], color='#8e44ad'); ax.set_ylabel('EXAMPLE $ impact'); ax.set_title('Boarding contribution impact (EXAMPLE $185/h — not billed)'); ax.tick_params(axis='x', rotation=45); fig.tight_layout(); fig.savefig(charts / 'boarding_contribution_impact.png', dpi=120); plt.close()

ops_path = OUT / '_ops_brief_summary_2026-10-05.json'
if ops_path.exists():
    ops = json.loads(ops_path.read_text()); ops['finance_advanced'] = True
    ops['finance_snapshot_note'] = 'Finance SNAPSHOT advanced to 2026-10-05T07:00 America/Chicago (2–3 Oct restated on encounter volumes)'
    ops_path.write_text(json.dumps(ops, indent=2) + '\n')

print(json.dumps({k_: summary[k_] for k_ in ['restate', 'scale04', 'frac05', 'k4', 'k5', 'den04', 'ot04_by_cc', 'ot05_by_cc', 'ph04', 'n_board', 'bh_snap', 'mtd']}, indent=1, default=float))
print({k_: round(v['gap']) for k_, v in summary['gaps'].items()})
print(kpi[kpi.date >= '2026-09-27'][['date', 'is_partial_day', 'net_revenue', 'total_expense', 'operating_margin_pct', 'ot_dollars', 'lwbs_count', 'cash_collections']].to_string())
print(ar.to_string())
