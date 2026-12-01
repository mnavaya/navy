"""Advance finance SNAPSHOT to 2026-10-14 07:00.
- Close Oct 13 (Tue) full from Oct 6 Tuesday template: non-OPD rows x ED+Casualty encounter ratio,
  OPD-source rows and CC-OPD expense x OPD visit ratio (zero-divide guard: template OPD=0 -> scale_opd=0).
  OT from staffing (shift_date 2026-10-13) x $78; agency $0; boarding 100.0h continuation; LWBS from ED+Cas.
- Add Oct 14 (Wed) partial through 07:00 from Oct 7 Wednesday template x pre-07 ED+Cas share; CC-OPD revenue,
  encounters and template expense zeroed (no OPD arrivals by 07:00). OT = night Oct 13 + day Oct 14 staffing.
- No restatement of earlier closes (1-12 Oct stay as booked).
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
SNAP = datetime(2026, 10, 14, 7, 0, tzinfo=TZ)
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

opd = enc[enc['encounter_type'] == 'opd_visit']
def opd_count(ds): return int((opd['d'] == ds).sum())

# ---------- 1. Close Oct 13 (Tuesday) ----------
D, T = '2026-10-13', '2026-10-06'
rev = rev[rev['date'] != D]; exp = exp[exp['date'] != D]; kpi = kpi[kpi['date'] != D]
scale = edc_count(D) / edc_count(T); scale_opd = (opd_count(D) / opd_count(T)) if opd_count(T) else 0.0
ot = ot_rows(staff[staff['shift_date'] == date(2026, 10, 13)])
r = rev[rev['date'] == T].copy(); r['date'] = D; r['is_partial_day'] = 0
f = r['source'].map(lambda s: scale_opd if s == 'opd' else scale)
for c in MONEY: r[c] = (r[c] * f).round(2)
r['encounter_count'] = (r['encounter_count'] * f).round().astype(int)
e = exp[(exp['date'] == T) & (exp['category'] != 'ot_premium')].copy(); e['date'] = D; e['is_partial_day'] = 0
fe = e['cost_center_id'].map(lambda cc: scale_opd if cc == 'CC-OPD' else scale)
e['amount'] = (e['amount'] * fe).round(2); e['hours_if_labor'] = e['hours_if_labor'] * fe
e.loc[e['category'] == 'agency', 'amount'] = 0.0
e = pd.concat([e, pd.DataFrame([{'date': D, 'cost_center_id': cc, 'category': 'ot_premium',
     'amount': round(a, 2), 'hours_if_labor': round(a / OT_RATE, 2), 'is_partial_day': 0} for cc, a in sorted(ot.items()) if a > 0])], ignore_index=True)
day = edc[edc['d'] == D]
lwbs = int((day['current_status'] == 'left_without_being_seen').sum())
k_close = kpi_row(D, 0, r, e, sum(ot.values()), 100.0, lwbs)

# ---------- 2. Oct 14 (Wednesday) partial ----------
P, TP = '2026-10-14', '2026-10-07'
rev = rev[rev['date'] != P]; exp = exp[exp['date'] != P]; kpi = kpi[kpi['date'] != P]
frac = (edc_count(P, pre07=True) / edc_count(TP)) if edc_count(TP) else 0.0
opd_pre07 = int(((opd['d'] == P) & (opd['h'] < 7)).sum())
ot_p = ot_rows(pd.concat([staff[(staff['shift_date'] == date(2026, 10, 13)) & (staff['shift'] == 'night')],
                          staff[(staff['shift_date'] == date(2026, 10, 14)) & (staff['shift'] == 'day')]]))
rp = rev[rev['date'] == TP].copy(); rp['date'] = P; rp['is_partial_day'] = 1
for c in MONEY: rp[c] = (rp[c] * frac).round(2)
rp['encounter_count'] = (rp['encounter_count'] * frac).round().astype(int)
mo = rp['cost_center_id'] == 'CC-OPD'
for c in MONEY: rp.loc[mo, c] = 0.0
rp.loc[mo, 'encounter_count'] = 0
ep = exp[(exp['date'] == TP) & (exp['category'] != 'ot_premium')].copy(); ep['date'] = P; ep['is_partial_day'] = 1
ep['amount'] = (ep['amount'] * frac).round(2); ep['hours_if_labor'] = ep['hours_if_labor'] * frac
ep.loc[ep['category'] == 'agency', 'amount'] = 0.0
meo = ep['cost_center_id'] == 'CC-OPD'
ep.loc[meo, 'amount'] = 0.0; ep.loc[meo, 'hours_if_labor'] = 0.0
ep = pd.concat([ep, pd.DataFrame([{'date': P, 'cost_center_id': cc, 'category': 'ot_premium',
     'amount': round(a, 2), 'hours_if_labor': round(a / OT_RATE, 2), 'is_partial_day': 1} for cc, a in sorted(ot_p.items()) if a > 0])], ignore_index=True)
wb = enc[(enc['current_status'] == 'waiting_for_bed') & (enc['boarding_start_ts'] <= pd.Timestamp(SNAP))]
n_board = len(wb); bh_snap = float(((pd.Timestamp(SNAP) - wb['boarding_start_ts']).dt.total_seconds() / 3600).sum())
longest = float(((pd.Timestamp(SNAP) - wb['boarding_start_ts']).dt.total_seconds() / 3600).max())
lwbs_p = int((edc[(edc['d'] == P) & (edc['h'] < 7)]['current_status'] == 'left_without_being_seen').sum())
k_p = kpi_row(P, 1, rp, ep, sum(ot_p.values()), bh_snap, lwbs_p)

rev = pd.concat([rev, r, rp], ignore_index=True).sort_values(['date', 'cost_center_id', 'payer_class'], kind='stable')
exp = pd.concat([exp, e, ep], ignore_index=True).sort_values(['date', 'cost_center_id', 'category'], kind='stable')
kpi = pd.concat([kpi, pd.DataFrame([k_close, k_p])], ignore_index=True).sort_values('date')

# AR aging -> 2026-10-14 (small synthetic drift, same convention as prior refreshes)
ar['snapshot_date'] = '2026-10-14'
for payer, deltas in {'medicaid': {'d61_90': 600, 'total_ar': 600, 'days_in_ar': 0.1},
                      'self_pay': {'d90_plus': 400, 'total_ar': 400, 'days_in_ar': 0.1},
                      'commercial': {'current_0_30': -800, 'total_ar': -800, 'days_in_ar': 0.0},
                      'medicare': {'current_0_30': 400, 'total_ar': 400, 'days_in_ar': 0.0}}.items():
    m = ar['payer_class'] == payer
    for k_, v in deltas.items(): ar.loc[m, k_] = ar.loc[m, k_] + v
ar['days_in_ar'] = ar['days_in_ar'].round(1)

rev.to_csv(FIN / 'revenue_daily.csv', index=False); exp.to_csv(FIN / 'expense_daily.csv', index=False)
kpi.to_csv(FIN / 'finance_kpis.csv', index=False); ar.to_csv(FIN / 'ar_aging.csv', index=False)

MD = 13; DIM = 31; LO, HI = '2026-10-01', '2026-10-13'
km = kpi[(kpi['date'] >= LO) & (kpi['date'] <= HI) & (kpi['is_partial_day'] == 0)]
rm = rev[(rev['date'] >= LO) & (rev['date'] <= HI) & (rev['is_partial_day'] == 0)]
em = exp[(exp['date'] >= LO) & (exp['date'] <= HI) & (exp['is_partial_day'] == 0)]
ob = bud[bud['month'] == '2026-10']
bn, be = float(ob['budget_net_revenue'].sum()), float(ob['budget_total_expense'].sum())
gaps = {}
for _, row in ob.iterrows():
    cc = row['cost_center_id']
    n = float(rm[rm['cost_center_id'] == cc]['net_revenue'].sum()); e_ = float(em[em['cost_center_id'] == cc]['amount'].sum())
    gaps[cc] = {'net': n, 'exp': e_, 'gap': (n - e_) - (row['budget_net_revenue'] - row['budget_total_expense']) * MD / DIM}
mtd_net, mtd_exp = float(km['net_revenue'].sum()), float(km['total_expense'].sum())
summary = {
    'scale_close': scale, 'scale_close_opd': scale_opd, 'frac_partial': frac, 'opd_pre07_partial': opd_pre07,
    'edc': {D: edc_count(D), T: edc_count(T), P + '_pre07': edc_count(P, True), TP: edc_count(TP)},
    'opd': {D: opd_count(D), T: opd_count(T), P + '_pre07': opd_pre07, TP: opd_count(TP)},
    'kc': k_close, 'kp': k_p, 'den_close': float(r['denials'].sum()),
    'ot_close_by_cc': dict(sorted({k_: round(v, 2) for k_, v in ot.items()}.items(), key=lambda x: -x[1])),
    'ot_partial_by_cc': dict(sorted({k_: round(v, 2) for k_, v in ot_p.items()}.items(), key=lambda x: -x[1])),
    'exp_close_by_cat': e.groupby('category')['amount'].sum().to_dict(),
    'agency_template': float(exp[(exp['date'] == T) & (exp['category'] == 'agency')]['amount'].sum()),
    'ph_close': e[e['category'] == 'pharmacy'].groupby('cost_center_id')['amount'].sum().sort_values(ascending=False).to_dict(),
    'sup_close': e[e['category'].isin(['med_surg_supplies', 'implants', 'blood'])].groupby('category')['amount'].sum().to_dict(),
    'n_board': n_board, 'bh_snap': bh_snap, 'longest': longest,
    'mtd': {'days': MD, 'net': mtd_net, 'exp': mtd_exp, 'margin': round(100 * (mtd_net - mtd_exp) / mtd_net, 1),
            'ot': float(km['ot_dollars'].sum()), 'cash': float(km['cash_collections'].sum()),
            'board_h': float(km['boarding_hours'].sum()), 'board_imp': float(km['boarding_contribution_impact'].sum()), 'lwbs': int(km['lwbs_count'].sum()),
            'lwbs_imp': float(km['lwbs_estimated_lost_contribution'].sum()), 'den': float(rm['denials'].sum()),
            'bud_net': bn * MD / DIM, 'bud_exp': be * MD / DIM, 'daily_bud_net': bn / DIM, 'daily_bud_exp': be / DIM,
            'bud_margin': round(100 * (bn - be) / bn, 1)},
    'gaps': dict(sorted(gaps.items(), key=lambda x: x[1]['gap'])),
    'ar': ar.to_dict(orient='records'),
    'kpi_recent': kpi[kpi['date'] >= '2026-10-01'].to_dict(orient='records'),
}
(FIN / '_brief_summary.json').write_text(json.dumps(summary, indent=2, default=float))

(FIN / 'SNAPSHOT_SYNC.md').write_text(f"""# Finance SNAPSHOT sync

**Ops SNAPSHOT:** `2026-10-14T07:00:00-05:00` America/Chicago  
**Finance advanced (this refresh):**
- **2026-10-13** closed as **full day** (`is_partial_day=0`) from Oct 6 Tuesday template: non-OPD rows × ED+Cas encounters ({edc_count(D)}/{edc_count(T)} = {scale:.4f}); OPD rows × OPD visits ({opd_count(D)}/{opd_count(T)} = {scale_opd:.4f}). OT from staffing × $78; agency $0; boarding 100.0h (continuation convention); LWBS {lwbs} from ER+Casualty encounters.
- **2026-10-14** Wednesday morning **partial** through 07:00 (`is_partial_day=1`) from Oct 7 Wednesday template × pre-07 ED+Cas share ({edc_count(P, True)}/{edc_count(TP)} = {frac:.4f}); CC-OPD revenue, encounters and template expense zeroed ({opd_pre07} OPD arrivals by 07:00). OT = night 13 Oct + day 14 Oct staffing (${sum(ot_p.values()):,.0f}). Boarders at snap {n_board} / {bh_snap:.1f}h.
- No restatement of 1–12 Oct. Ops data is regenerated each morning, so encounter history can shift slightly; closes are kept as booked.
- **AR aging** `snapshot_date` → **2026-10-14** (synthetic drift). Budget interim 2026-10 (Sep carry-forward) unchanged.
- Backup of the prior CSVs: `/tmp/finbak_1014`.

**Last full financial day:** **13 Oct 2026**. Primary MTD **1–13 Oct (13/31)**. ER/wait_times arrival counts remain inflated by duplicate IDs (ops flag); finance uses ED+Casualty encounter counts. Boarding × **EXAMPLE $185/h**, LWBS × **EXAMPLE $420** — planning assumptions, not billed revenue. Synthetic / de-identified only.
""")

charts = FIN / 'charts'; charts.mkdir(exist_ok=True)
k = kpi[kpi['is_partial_day'] == 0].tail(14).copy(); k['date'] = pd.to_datetime(k['date'])
fig, ax = plt.subplots(figsize=(8, 3.2))
ax.plot(k['date'], k['net_revenue'] / 1e6, marker='o', label='Net revenue'); ax.plot(k['date'], k['total_expense'] / 1e6, marker='o', label='Total expense')
ax.set_ylabel('$ millions'); ax.set_title('RGH net revenue vs expense (full days)'); ax.legend(); ax.grid(True, alpha=0.3); fig.tight_layout(); fig.savefig(charts / 'net_revenue_vs_expense.png', dpi=120); plt.close()
fig, ax = plt.subplots(figsize=(8, 3.2))
ax.bar(k['date'].dt.strftime('%m-%d'), k['ot_dollars'], color='#c0392b'); ax.set_ylabel('OT $'); ax.set_title('Labor OT dollars (full days)'); ax.tick_params(axis='x', rotation=45); fig.tight_layout(); fig.savefig(charts / 'labor_ot_dollars.png', dpi=120); plt.close()
fig, ax = plt.subplots(figsize=(8, 3.2))
ax.bar(k['date'].dt.strftime('%m-%d'), k['boarding_contribution_impact'], color='#8e44ad'); ax.set_ylabel('EXAMPLE $ impact'); ax.set_title('Boarding contribution impact (EXAMPLE $185/h — not billed)'); ax.tick_params(axis='x', rotation=45); fig.tight_layout(); fig.savefig(charts / 'boarding_contribution_impact.png', dpi=120); plt.close()

ops_path = OUT / '_ops_brief_summary_2026-10-14.json'
if ops_path.exists():
    ops = json.loads(ops_path.read_text()); ops['finance_advanced'] = True
    ops['finance_snapshot_note'] = 'Finance SNAPSHOT advanced to 2026-10-14T07:00 America/Chicago'
    ops_path.write_text(json.dumps(ops, indent=2) + '\n')

s = {k_: v for k_, v in summary.items() if k_ not in ('gaps', 'ar', 'kpi_recent')}
print(json.dumps(s, indent=1, default=float))
print({k_: round(v['gap']) for k_, v in summary['gaps'].items()})
print(kpi[kpi.date >= '2026-10-01'][['date', 'is_partial_day', 'net_revenue', 'total_expense', 'operating_margin_pct', 'labor_as_pct_of_nps', 'ot_dollars', 'lwbs_count', 'cash_collections']].to_string())
print(ar.to_string())
