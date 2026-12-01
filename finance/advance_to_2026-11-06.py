"""Advance finance SNAPSHOT 2026-11-05 07:00 -> 2026-11-06 07:00. Nov 5 full close from Oct 29 template; Nov 6 partial from Oct 30.
(derived from advance_to_2026-10-24.py)
- Close Oct 14..22 as full days, each from the same weekday one week earlier (rolling; Oct 21/22 use the
  reconstructed Oct 14/15 closes). Non-OPD rows x ED+Cas ratio, OPD rows x OPD ratio (zero-divide guard).
  OT from staffing x $78; agency $0; boarding 100.0h continuation; LWBS from ED+Cas encounters.
- Oct 23 (Fri) partial through 07:00 from Oct 16 template x pre-07 ED+Cas share; CC-OPD zeroed.
- Ops history for Oct 15-22 was regenerated this morning, so these closes are RECONSTRUCTIONS.
- AR aging NOT refreshed (no source); stays at the 2026-10-14 snapshot. No restatement of 1-13 Oct.
"""
from __future__ import annotations
import json
from pathlib import Path
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo
import pandas as pd

OUT = Path('/workspace/hospital-ops'); FIN = OUT / 'finance'
TZ = ZoneInfo('America/Chicago')
OT_RATE, BOARD_RATE, LWBS_RATE = 78.0, 185.0, 420.0
SNAP = datetime(2026, 11, 6, 7, 0, tzinfo=TZ)
UNIT_TO_CC = {'ICU': 'CC-ICU', 'HDU/Stepdown': 'CC-HDU', 'Isolation': 'CC-ISO', 'Observation': 'CC-OBS',
    'Pediatrics': 'CC-PED', 'Cardiology/Telemetry': 'CC-CAR', 'Orthopedics': 'CC-ORT', 'Surgical': 'CC-SUR',
    'MedSurg A': 'CC-MSA', 'MedSurg B': 'CC-MSB', 'ER': 'CC-ER', 'Casualty': 'CC-CAS', 'OPD Medicine': 'CC-OPD',
    'OPD Surgery': 'CC-SUR', 'OPD Pediatrics': 'CC-PED', 'OPD Orthopedics': 'CC-ORT', 'OPD Cardiology': 'CC-CAR'}
MONEY = ['gross_charges', 'contractual_adjustments', 'charity_care', 'denials', 'net_revenue', 'cash_collections']
rev = pd.read_csv(FIN / 'revenue_daily.csv'); exp = pd.read_csv(FIN / 'expense_daily.csv')
kpi = pd.read_csv(FIN / 'finance_kpis.csv'); bud = pd.read_csv(FIN / 'budget_monthly.csv'); ar = pd.read_csv(FIN / 'ar_aging.csv')
staff = pd.read_csv(OUT / 'staffing.csv'); staff['shift_date'] = pd.to_datetime(staff['shift_date']).dt.date
enc = pd.read_csv(OUT / 'patients_encounters.csv')
for c in ['arrival_ts', 'boarding_start_ts']:
    enc[c] = pd.to_datetime(enc[c], format='mixed', utc=True).dt.tz_convert(TZ)
enc['d'] = enc['arrival_ts'].dt.strftime('%Y-%m-%d'); enc['h'] = enc['arrival_ts'].dt.hour
edc = enc[enc['encounter_type'].isin(['ed_visit', 'casualty_visit'])]; opd = enc[enc['encounter_type'] == 'opd_visit']
def edc_count(ds, pre07=False):
    x = edc[edc['d'] == ds]; return int((x['h'] < 7).sum()) if pre07 else len(x)
def opd_count(ds): return int((opd['d'] == ds).sum())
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
            'labor_as_pct_of_nps': round(100 * lab / net, 2) if net else 0, 'ot_dollars': round(ot, 2),
            'boarding_hours': round(bh, 1), 'boarding_contribution_impact': round(bh * BOARD_RATE, 1),
            'boarding_rate_note': 'EXAMPLE planning rate $185/boarded-hour — not billed revenue',
            'lwbs_count': lwbs, 'lwbs_estimated_lost_contribution': round(lwbs * LWBS_RATE, 1),
            'lwbs_rate_note': 'EXAMPLE planning rate $420/LWBS — not billed revenue',
            'cash_collections': round(float(r['cash_collections'].sum()), 2)}
def ot_cc_rows(D, ot, partial):
    return pd.DataFrame([{'date': D, 'cost_center_id': cc, 'category': 'ot_premium', 'amount': round(a, 2),
        'hours_if_labor': round(a / OT_RATE, 2), 'is_partial_day': partial} for cc, a in sorted(ot.items()) if a > 0])
log = {}
for i in range(1):
    d = date(2026, 11, 5) + timedelta(days=i); D = d.isoformat(); T = (d - timedelta(days=7)).isoformat()
    rev = rev[rev['date'] != D]; exp = exp[exp['date'] != D]; kpi = kpi[kpi['date'] != D]
    sc = edc_count(D) / edc_count(T) if edc_count(T) else 0.0
    so = opd_count(D) / opd_count(T) if opd_count(T) else 0.0
    ot = ot_rows(staff[staff['shift_date'] == d])
    r = rev[rev['date'] == T].copy(); r['date'] = D; r['is_partial_day'] = 0
    f = r['source'].map(lambda s: so if s == 'opd' else sc)
    for c in MONEY: r[c] = (r[c] * f).round(2)
    r['encounter_count'] = (r['encounter_count'] * f).round().astype(int)
    e = exp[(exp['date'] == T) & (exp['category'] != 'ot_premium')].copy(); e['date'] = D; e['is_partial_day'] = 0
    fe = e['cost_center_id'].map(lambda cc: so if cc == 'CC-OPD' else sc)
    e['amount'] = (e['amount'] * fe).round(2); e['hours_if_labor'] = e['hours_if_labor'] * fe
    e.loc[e['category'] == 'agency', 'amount'] = 0.0
    e = pd.concat([e, ot_cc_rows(D, ot, 0)], ignore_index=True)
    lw = int((edc[edc['d'] == D]['current_status'] == 'left_without_being_seen').sum())
    k = kpi_row(D, 0, r, e, sum(ot.values()), 100.0, lw)
    rev = pd.concat([rev, r], ignore_index=True); exp = pd.concat([exp, e], ignore_index=True); kpi = pd.concat([kpi, pd.DataFrame([k])], ignore_index=True)
    log[D] = {'tmpl': T, 'edc': (edc_count(D), edc_count(T)), 'opd': (opd_count(D), opd_count(T)), 'scale': round(sc, 3), 'scale_opd': round(so, 3),
              'den': round(float(r['denials'].sum())), 'ot_by_cc': {k_: round(v) for k_, v in sorted(ot.items(), key=lambda x: -x[1])[:4]},
              'ph': e[e['category'] == 'pharmacy'].groupby('cost_center_id')['amount'].sum().sort_values(ascending=False).head(3).round().to_dict()}
# partial Oct 23
P, TP = '2026-11-06', '2026-10-30'
rev = rev[rev['date'] != P]; exp = exp[exp['date'] != P]; kpi = kpi[kpi['date'] != P]
frac = edc_count(P, True) / edc_count(TP) if edc_count(TP) else 0.0
ot_p = ot_rows(pd.concat([staff[(staff["shift_date"] == date(2026, 11, 5)) & (staff["shift"] == "night")],
                          staff[(staff["shift_date"] == date(2026, 11, 6)) & (staff["shift"] == "day")]]))
rp = rev[rev['date'] == TP].copy(); rp['date'] = P; rp['is_partial_day'] = 1
for c in MONEY: rp[c] = (rp[c] * frac).round(2)
rp['encounter_count'] = (rp['encounter_count'] * frac).round().astype(int)
mo = rp['cost_center_id'] == 'CC-OPD'
for c in MONEY: rp.loc[mo, c] = 0.0
rp.loc[mo, 'encounter_count'] = 0
ep = exp[(exp['date'] == TP) & (exp['category'] != 'ot_premium')].copy(); ep['date'] = P; ep['is_partial_day'] = 1
ep['amount'] = (ep['amount'] * frac).round(2); ep['hours_if_labor'] = ep['hours_if_labor'] * frac
ep.loc[ep['category'] == 'agency', 'amount'] = 0.0
ep.loc[ep['cost_center_id'] == 'CC-OPD', ['amount', 'hours_if_labor']] = 0.0
ep = pd.concat([ep, ot_cc_rows(P, ot_p, 1)], ignore_index=True)
wb = enc[(enc['current_status'] == 'waiting_for_bed') & (enc['boarding_start_ts'] <= pd.Timestamp(SNAP))]
hrs = (pd.Timestamp(SNAP) - wb['boarding_start_ts']).dt.total_seconds() / 3600
lwp = int((edc[(edc['d'] == P) & (edc['h'] < 7)]['current_status'] == 'left_without_being_seen').sum())
kp = kpi_row(P, 1, rp, ep, sum(ot_p.values()), float(hrs.sum()), lwp)
rev = pd.concat([rev, rp], ignore_index=True).sort_values(['date', 'cost_center_id', 'payer_class'], kind='stable')
exp = pd.concat([exp, ep], ignore_index=True).sort_values(['date', 'cost_center_id', 'category'], kind='stable')
kpi = pd.concat([kpi, pd.DataFrame([kp])], ignore_index=True).sort_values('date')
rev.to_csv(FIN / 'revenue_daily.csv', index=False); exp.to_csv(FIN / 'expense_daily.csv', index=False); kpi.to_csv(FIN / 'finance_kpis.csv', index=False)
# MTD 1-22
MD, DIM, LO, HI = 31, 31, '2026-10-01', '2026-10-31'
km = kpi[(kpi.date >= LO) & (kpi.date <= HI) & (kpi.is_partial_day == 0)]
rm = rev[(rev.date >= LO) & (rev.date <= HI) & (rev.is_partial_day == 0)]; em = exp[(exp.date >= LO) & (exp.date <= HI) & (exp.is_partial_day == 0)]
ob = bud[bud.month == '2026-10']; bn, be = float(ob.budget_net_revenue.sum()), float(ob.budget_total_expense.sum())
gaps = {}
for _, row in ob.iterrows():
    cc = row.cost_center_id; n = float(rm[rm.cost_center_id == cc].net_revenue.sum()); x = float(em[em.cost_center_id == cc].amount.sum())
    gaps[cc] = round((n - x) - (row.budget_net_revenue - row.budget_total_expense) * MD / DIM)
# gap through 13 Oct for trend
em13 = em[em.date <= '2026-10-13']; rm13 = rm[rm.date <= '2026-10-13']
g13 = {cc: round((float(rm13[rm13.cost_center_id == cc].net_revenue.sum()) - float(em13[em13.cost_center_id == cc].amount.sum())) - (r_.budget_net_revenue - r_.budget_total_expense) * 13 / DIM) for cc, r_ in ob.set_index('cost_center_id').iterrows()}
mn, mx = float(km.net_revenue.sum()), float(km.total_expense.sum())
summ = {'log': log, 'partial': kp, 'frac': frac, 'boarders': len(wb), 'longest': float(hrs.max()) if len(hrs) else 0,
  'ot_partial_by_cc': {k_: round(v) for k_, v in sorted(ot_p.items(), key=lambda x: -x[1])},
  'mtd': {'net': mn, 'exp': mx, 'margin': round(100 * (mn - mx) / mn, 1), 'ot': float(km.ot_dollars.sum()), 'cash': float(km.cash_collections.sum()),
          'board_imp': float(km.boarding_contribution_impact.sum()), 'lwbs': int(km.lwbs_count.sum()), 'lwbs_imp': float(km.lwbs_estimated_lost_contribution.sum()),
          'den': float(rm.denials.sum()), 'bud_net': bn * MD / DIM, 'bud_exp': be * MD / DIM, 'bud_margin': round(100 * (bn - be) / bn, 1)},
  'gaps': dict(sorted(gaps.items(), key=lambda x: x[1])), 'gaps13': g13,
  'den_by_payer_22': rev[rev.date == '2026-11-05'].groupby('payer_class').denials.sum().round().to_dict(),
  'den_15_22': float(rev[(rev.date >= '2026-10-15') & (rev.date <= '2026-10-31')].denials.sum()),
  'ph_mtd_by_cc': em[em.category == 'pharmacy'].groupby('cost_center_id').amount.sum().sort_values(ascending=False).head(4).round().to_dict(),
  'agency_mtd': float(em[em.category == 'agency'].amount.sum())}
(FIN / '_brief_summary.json').write_text(json.dumps(summ, indent=1, default=float))
_unused = ("""# Finance SNAPSHOT sync

**Ops SNAPSHOT:** `2026-10-23T07:00:00-05:00` America/Chicago
- **14–22 Oct** closed as full days, each from the same weekday one week earlier (rolling) scaled by ED+Casualty and OPD visit counts; OT from staffing × $78; agency $0; boarding 100.0h continuation; LWBS from encounters. These are **reconstructions**: the box was down 15–22 Oct and the ops feed regenerated that history on 23 Oct.
- **23 Oct** partial through 07:00 from the 16 Oct template × pre-07 ED+Cas share; CC-OPD zeroed.
- **AR aging not refreshed** (still the 14 Oct snapshot). Interim Oct budget (Sep carry-forward) unchanged. No restatement of 1–13 Oct.
- Backup of prior CSVs: `/tmp/finbak_1023`. Boarding × EXAMPLE $185/h, LWBS × EXAMPLE $420 are planning assumptions, not billed revenue.
""")
nov=kpi[(kpi.date>='2026-11-01')&(kpi.is_partial_day==0)]
summ['nov_mtd']={'net':float(nov.net_revenue.sum()),'exp':float(nov.total_expense.sum()),'ot':float(nov.ot_dollars.sum()),'cash':float(nov.cash_collections.sum()),'lwbs':int(nov.lwbs_count.sum()),'board':float(nov.boarding_contribution_impact.sum()),'den':float(rev[(rev.date>='2026-11-01')&(rev.is_partial_day==0)].denials.sum())}
(FIN / '_brief_summary.json').write_text(json.dumps(summ, indent=1, default=float))
print(json.dumps(summ, indent=1, default=float))
print(kpi[kpi.date >= '2026-10-12'][['date', 'is_partial_day', 'net_revenue', 'total_expense', 'operating_margin_pct', 'ot_dollars', 'lwbs_count', 'cash_collections']].to_string())
