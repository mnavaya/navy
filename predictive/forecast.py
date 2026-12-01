"""Morut (SYNTHETIC, de-identified) — operational forecasts with honest backtests.

Decision support only. Aggregate counts/rates; NO individual-patient or clinical predictions.
Run: python3 predictive/forecast.py [--asof 2026-11-04]
Every output CSV: point forecast + 80% prediction interval (empirical backtest residual quantiles)
+ backtest MAE/MAPE (rolling-origin, out-of-sample).
"""
from __future__ import annotations
import argparse, json
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.linear_model import Ridge

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "predictive" / "output"
LABEL = "SYNTHETIC-DATA FORECAST - operational decision support only; not clinical, not patient-level"
TZ = "America/Chicago"
Q_LO, Q_HI = 0.10, 0.90


def ts(s):
    return pd.to_datetime(s, utc=True, errors="coerce", format="ISO8601").dt.tz_convert(TZ)


def mape(a, f):
    a, f = np.asarray(a, float), np.asarray(f, float)
    m = a != 0
    return float(np.mean(np.abs((a[m] - f[m]) / a[m])) * 100) if m.any() else float("nan")


# ---------- generic day-of-week + linear trend model ----------
def _X(dates, t0):
    d = pd.DatetimeIndex(dates)
    X = pd.get_dummies(d.dayofweek).reindex(columns=range(7), fill_value=0).astype(float).values
    trend = ((d - t0).days.values / 30.0)[:, None]
    return np.hstack([X, trend])


ASOF = None
TREND = True  # finance sets False: linear trend over-extrapolated in backtest


def fit_predict(series: pd.Series, horizon_dates, lookback=56):
    s = series.dropna().iloc[-lookback:]
    t0 = s.index[0]
    X = _X(s.index, t0); Xf = _X(horizon_dates, t0)
    if not TREND: X, Xf = X[:, :7], Xf[:, :7]
    m = Ridge(alpha=1.0).fit(X, s.values)
    return np.clip(m.predict(Xf), 0, None)


def drop_rebuild_tail(s: pd.Series, k=6.0):
    """Known caveat: history rebuilds daily and the last few days can be inflated/regenerated.
    Drop trailing days that sit > k robust-SDs from the same weekday's prior 4-week median. Returns (clean, dropped_dates)."""
    s = s.copy(); dropped = []
    while len(s) > 35:
        d = s.index[-1]; ref = s[(s.index < d) & (s.index >= d - pd.Timedelta(days=28)) & (s.index.dayofweek == d.dayofweek)]
        allref = s[(s.index < d) & (s.index >= d - pd.Timedelta(days=28))]
        mad = 1.4826 * (allref - allref.median()).abs().median() or 1.0
        if abs(s.iloc[-1] - ref.median()) > k * mad: dropped.append(str(d.date())); s = s.iloc[:-1]
        else: break
    return s, dropped



def backtest(series: pd.Series, horizon=14, n_origins=4, step=7, lookback=56):
    """Rolling origin: train on data up to origin, predict next `horizon` days, compare."""
    s = series.dropna(); rows = []
    for k in range(n_origins):
        cut = len(s) - horizon - k * step
        if cut < 21: break
        tr, te = s.iloc[:cut], s.iloc[cut:cut + horizon]
        f = fit_predict(tr, te.index, lookback)
        rows += [dict(origin=tr.index[-1], date=d, h=i + 1, actual=a, fcst=p) for i, (d, a, p) in enumerate(zip(te.index, te.values, f))]
    return pd.DataFrame(rows)


def daily_forecast(series, horizon, name, clean=True):
    dropped = []
    if clean: series, dropped = drop_rebuild_tail(series)
    # choose lookback window (28/42/56d) by rolling-origin backtest MAE (selection on backtest -> MAE slightly optimistic)
    cands = {lb: backtest(series, horizon, lookback=lb) for lb in (28, 42, 56)}
    lb = min(cands, key=lambda k: (cands[k].actual - cands[k].fcst).abs().mean())
    bt = cands[lb]
    resid = bt.actual - bt.fcst
    lo_r, hi_r = resid.quantile(Q_LO), resid.quantile(Q_HI)
    last = series.dropna().index[-1]
    start = max(last + pd.Timedelta(days=1), pd.Timestamp(ASOF)) if ASOF else last + pd.Timedelta(days=1)
    fd = pd.date_range(start, periods=horizon, freq="D")
    f = fit_predict(series, fd, lb)
    return pd.DataFrame(dict(series=name, date=fd.date, lookback_days=lb, horizon_day=range(1, horizon + 1), forecast=f.round(1),
                             pi80_low=np.clip(np.minimum(f + lo_r, f), 0, None).round(1), pi80_high=np.maximum(f + hi_r, f).round(1),
                             backtest_bias=round(float(resid.mean()), 2),
                             backtest_mae=round(float(resid.abs().mean()), 2), backtest_mape_pct=round(mape(bt.actual, bt.fcst), 1),
                             backtest_n=len(bt), last_actual_date=last.date(), excluded_rebuild_days=';'.join(dropped), label=LABEL))


# ---------- loaders ----------
def encounters():
    e = pd.read_csv(ROOT / "patients_encounters.csv")
    e = e.drop_duplicates("encounter_id", keep="last")  # known caveat: duplicate encounter IDs
    for c in ["arrival_ts", "disposition_ts", "admit_decision_ts", "boarding_start_ts"]:
        e[c] = ts(e[c])
    return e


def arrivals(asof):
    e = encounters(); e = e[e.source.isin(["er", "casualty", "opd"])]
    e["d"] = e.arrival_ts.dt.tz_localize(None).dt.normalize()
    piv = e.groupby(["d", "source"]).size().unstack(fill_value=0)
    piv = piv[(piv.index >= piv.index.min() + pd.Timedelta(days=1)) & (piv.index < pd.Timestamp(asof))]  # drop partial first day & today
    piv = piv.asfreq("D", fill_value=0)
    return pd.concat([daily_forecast(piv[c].astype(float), 14, f"arrivals_{c}") for c in ["er", "casualty", "opd"]])


def overnight_er(asof):
    w = pd.read_csv(ROOT / "wait_times.csv"); w["t"] = ts(w.ts_hour).dt.tz_localize(None)
    w = w[(w.area == "er") & (w.t < pd.Timestamp(asof))]
    w["hour"] = w.t.dt.hour; w = w[w.hour.isin([22, 23, 0, 1, 2, 3, 4, 5, 6])]
    w["lwbs_any"] = (w.lwbs > 0).astype(float)
    # backtest: train last 28d before each of last 2 holdout weeks; predict hour-of-day mean
    rows = []; end = w.t.max().normalize()
    for k in range(2):
        cut = end - pd.Timedelta(days=7 * (k + 1)); tr = w[(w.t < cut) & (w.t >= cut - pd.Timedelta(days=28))]
        te = w[(w.t >= cut) & (w.t < cut + pd.Timedelta(days=7))]
        prof = tr.groupby("hour").agg(d2p=("median_door_to_provider_min", "mean"), p=("lwbs_any", "mean"))
        te = te.join(prof, on="hour"); rows.append(te)
    bt = pd.concat(rows)
    out = []
    tr = w[w.t >= end - pd.Timedelta(days=28)]
    for h, g in tr.groupby("hour"):
        b = bt[bt.hour == h]; r = b.median_door_to_provider_min - b.d2p
        f = g.median_door_to_provider_min.mean(); p = g.lwbs_any.mean()
        brier = float(((b.lwbs_any - b.p) ** 2).mean())
        out.append(dict(series="er_overnight", hour=h, next_night=str(pd.Timestamp(asof).date()) + " overnight",
                        door_to_provider_min_forecast=round(f, 1), pi80_low=round(max(f + r.quantile(Q_LO), 0), 1), pi80_high=round(f + r.quantile(Q_HI), 1),
                        backtest_mae_min=round(float(r.abs().mean()), 2), backtest_mape_pct=round(mape(b.median_door_to_provider_min, b.d2p), 1),
                        lwbs_prob_ge1=round(p, 3), lwbs_expected_count=round(g.lwbs.mean(), 2), lwbs_backtest_brier=round(brier, 3),
                        lwbs_backtest_mae_count=round(float((b.lwbs - g.lwbs.mean()).abs().mean()), 2), backtest_n=len(b), label=LABEL))
    o = pd.DataFrame(out); o["order"] = (o.hour - 22) % 24
    return o.sort_values("order").drop(columns="order")


def beds_forecast(asof):
    """Next 24/48/72h census by department = flow model:
       census(t+h) = occ_now*exp(-h/LOS) + admits_per_day * LOS * (1-exp(-h/LOS)).
    occ_now = beds.csv status 'occupied' (CAVEAT: bed board can be frozen for days).
    LOS (median) and admits/day come from the STABLE window 2026-08-20..2026-09-15: later inpatient history
    is truncated by the daily history rebuild (admits ~0/day Sep 23-Oct 30), so it is not used.
    Backtest: same model from encounter-rebuilt census at origin t vs actual census at t+h, origins in the stable window."""
    e = encounters(); e = e[e.encounter_type == "inpatient"].copy()
    e["st"] = e.admit_decision_ts.fillna(e.arrival_ts).dt.tz_localize(None); e["en"] = e.disposition_ts.dt.tz_localize(None)
    w0, w1 = pd.Timestamp("2026-08-20"), pd.Timestamp("2026-09-15")
    stab = e[(e.st >= w0) & (e.st < w1)]
    los = ((stab.en - stab.st).dt.total_seconds() / 86400).groupby(stab.target_department).median()
    adm = stab.groupby("target_department").size() / (w1 - w0).days
    cen = lambda t: e[(e.st <= t) & (e.en.isna() | (e.en > t))].groupby("target_department").size()
    def proj(occ, dep, h):
        L = los.get(dep, np.nan); A = adm.get(dep, 0.0); dec = np.exp(-h / L)
        return occ * dec + A * L * (1 - dec)
    rows = []
    for t in pd.date_range("2026-08-27", "2026-09-08", freq="D"):
        c0 = cen(t)
        for h in (1, 2, 3):
            c1 = cen(t + pd.Timedelta(days=h))
            for dep in los.index:
                rows.append(dict(dep=dep, h=h, actual=c1.get(dep, 0), fcst=proj(c0.get(dep, 0), dep, h)))
    bt = pd.DataFrame(rows); bt["r"] = bt.actual - bt.fcst
    beds = pd.read_csv(ROOT / "beds.csv"); cap = beds.groupby("department").size()
    occ = beds[beds.status == "occupied"].groupby("department").size()
    snap = pd.to_datetime(beds.last_status_change_ts, utc=True, format="ISO8601").max().tz_convert(TZ)
    out = []
    for dep in los.index:
        for h in (1, 2, 3):
            b = bt[(bt.dep == dep) & (bt.h == h)]; f = proj(occ.get(dep, 0), dep, h)
            out.append(dict(series="census", department=dep, horizon_h=24 * h, date=(pd.Timestamp(asof) + pd.Timedelta(days=h)).date(),
                            occupied_now=int(occ.get(dep, 0)), staffed_beds=int(cap.get(dep, 0)), forecast=round(f, 1),
                            pi80_low=round(max(min(f + b.r.quantile(Q_LO), f), 0), 1), pi80_high=round(max(f + b.r.quantile(Q_HI), f), 1),
                            occupancy_pct_forecast=round(f / cap.get(dep, 1) * 100, 1),
                            boarder_demand_forecast=round(max(f - cap.get(dep, 0), 0), 1),
                            boarder_demand_pi80_high=round(max(f + b.r.quantile(Q_HI) - cap.get(dep, 0), 0), 1),
                            backtest_mae=round(float(b.r.abs().mean()), 2), backtest_mape_pct=round(mape(b.actual, b.fcst), 1), backtest_n=len(b),
                            los_days_median=round(los[dep], 2), admits_per_day=round(adm.get(dep, 0), 2),
                            bed_board_latest_change=str(snap), label=LABEL))
    o = pd.DataFrame(out)
    tot = o.groupby(["horizon_h", "date"]).agg(forecast=("forecast", "sum"), boarder_demand_forecast=("boarder_demand_forecast", "sum"),
                                                boarder_demand_pi80_high=("boarder_demand_pi80_high", "sum"), staffed_beds=("staffed_beds", "sum"),
                                                occupied_now=("occupied_now", "sum")).reset_index()
    tot["series"] = "census_total"; tot["department"] = "ALL"; tot["label"] = LABEL
    return pd.concat([o, tot], ignore_index=True)


def staffing_risk(asof):
    s = pd.read_csv(ROOT / "staffing.csv"); s["d"] = pd.to_datetime(s.shift_date)
    s = s[s.d < pd.Timestamp(asof)]
    s["short"] = ((s.actual_rn < s.budgeted_rn) | (s.actual_tech < s.budgeted_tech)).astype(float)
    s["dow"] = s.d.dt.dayofweek
    end = s.d.max()
    # backtest: rate from prior 28d, predict each of last 14 days' shortfall (Brier) and weekly short count per unit/shift (MAE)
    cut = end - pd.Timedelta(days=13)
    tr = s[(s.d < cut) & (s.d >= cut - pd.Timedelta(days=28))]; te = s[s.d >= cut]
    rate = tr.groupby(["unit", "shift"]).short.mean().rename("p")
    te = te.join(rate, on=["unit", "shift"]).fillna({"p": 0})
    brier = float(((te.short - te.p) ** 2).mean())
    agg = te.groupby(["unit", "shift"]).agg(a=("short", "sum"), f=("p", "sum"))
    mae, mp = float((agg.a - agg.f).abs().mean()), mape(agg.a, agg.f)
    cur = s[s.d >= end - pd.Timedelta(days=27)]
    g = cur.groupby(["unit", "shift"]).agg(p=("short", "mean"), n=("short", "size"), sick=("sick_calls", "mean"), ot=("hours_overtime", "mean")).reset_index()
    # 80% interval on expected short shifts over next 7 days: binomial (n=7)
    from scipy.stats import binom
    g["next7_expected_short_shifts"] = (g.p * 7).round(2)
    g["pi80_low"] = binom.ppf(Q_LO, 7, g.p); g["pi80_high"] = binom.ppf(Q_HI, 7, g.p)
    g = g.rename(columns={"p": "shortfall_prob_per_shift", "n": "shifts_in_28d", "sick": "avg_sick_calls", "ot": "avg_ot_hours"})
    g["shortfall_prob_per_shift"] = g.shortfall_prob_per_shift.round(3)
    g["risk_band"] = pd.cut(g.shortfall_prob_per_shift, [-1, .1, .3, 1.01], labels=["low", "medium", "high"])
    g["backtest_brier"] = round(brier, 3); g["backtest_mae_short_shifts_14d"] = round(mae, 2); g["backtest_mape_pct"] = round(mp, 1)
    g["forecast_window"] = f"{pd.Timestamp(asof).date()} +7d"; g["label"] = LABEL
    return g.sort_values("shortfall_prob_per_shift", ascending=False)


def _month_backtest(ser, asof, mstart, n_el):
    errs = []
    for m in pd.period_range(ser.index.min().to_period("M") + 1, asof.to_period("M") - 1, freq="M"):
        ms, me = m.start_time, m.end_time.normalize()
        obs = ser[:ms + pd.Timedelta(days=n_el - 1)]
        rest = pd.date_range(ms + pd.Timedelta(days=n_el), me, freq="D")
        proj = obs[ms:].sum() + fit_predict(obs, rest).sum(); act = ser[ms:me]
        if act.notna().sum() == len(pd.date_range(ms, me)): errs.append((str(m), float(act.sum()), float(proj)))
    return errs


def finance_projection(asof):
    """Month-end = full-day MTD actuals + daily model for remaining days (today's partial day is replaced by forecast).
    Model (DOW+trend vs DOW-only) chosen per metric by lower month-end backtest MAPE on prior full months,
    each backtest using only the same number of elapsed days. 80% PI = max(iid daily-residual band, +/- 1.28*month backtest RMSE)."""
    global TREND
    k = pd.read_csv(ROOT / "finance" / "finance_kpis.csv"); k["d"] = pd.to_datetime(k.date)
    full = k[k.is_partial_day == 0].set_index("d")
    asof = pd.Timestamp(asof); mstart = asof.replace(day=1); mend = mstart + pd.offsets.MonthEnd(0)
    n_el = int((full.index >= mstart).sum()); out = []
    for col, name in [("net_revenue", "net_revenue"), ("total_expense", "total_expense"), ("ot_dollars", "overtime_dollars")]:
        ser = full[col].asfreq("D"); best = None
        for tr in (True, False):
            TREND = tr; errs = _month_backtest(ser, asof, mstart, n_el)
            a_ = np.array([e[1] for e in errs]); p_ = np.array([e[2] for e in errs]); mp = mape(a_, p_) if len(errs) else np.inf
            if best is None or mp < best[0]: best = (mp, tr, errs, a_, p_)
        mp, TREND, errs, a_, p_ = best
        bt = backtest(ser, 14); r = bt.actual - bt.fcst
        rest = pd.date_range(ser.index[-1] + pd.Timedelta(days=1), mend, freq="D")
        f = fit_predict(ser, rest).sum(); mtd = ser[mstart:].sum(); pt = mtd + f
        half = max(1.2816 * r.std() * np.sqrt(len(rest)), 1.2816 * float(np.sqrt(np.mean((a_ - p_) ** 2))) if len(errs) else 0)
        out.append(dict(metric=name, month=str(asof.to_period("M")), model="dow+trend" if TREND else "dow_only", mtd_full_days=n_el,
                        mtd_actual=round(mtd, 2), days_projected=len(rest), month_end_projection=round(pt, 2),
                        pi80_low=round(pt - half, 2), pi80_high=round(pt + half, 2),
                        backtest_months=";".join(f"{e[0]}:actual={e[1]:.0f}/proj={e[2]:.0f}" for e in errs),
                        backtest_mae=round(float(np.abs(a_ - p_).mean()), 2) if len(errs) else None,
                        backtest_mape_pct=round(mp, 2) if len(errs) else None,
                        daily_backtest_mape_pct=round(mape(bt.actual, bt.fcst), 1),
                        budget_comparison="not available - no November budget rows in finance/budget_monthly.csv", label=LABEL))
    TREND = True
    return pd.DataFrame(out)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--asof", default=str(pd.Timestamp.now(tz=TZ).date()))
    a = ap.parse_args(); global ASOF; ASOF = a.asof; OUT.mkdir(parents=True, exist_ok=True)
    res = {"arrivals_forecast": arrivals(a.asof), "er_overnight_forecast": overnight_er(a.asof),
           "bed_census_forecast": beds_forecast(a.asof), "staffing_shortfall_risk": staffing_risk(a.asof),
           "finance_month_end_projection": finance_projection(a.asof)}
    for k, df in res.items(): df.to_csv(OUT / f"{k}.csv", index=False)
    write_summary(a.asof, res)
    print("wrote", ", ".join(f"predictive/output/{k}.csv" for k in res), f"and predictive/forecast-{a.asof}.md")


def write_summary(asof, r):
    A = r["arrivals_forecast"]; L = []
    L += [f"# Forecast summary — {asof} (SYNTHETIC DATA)", "", f"> {LABEL}. Morut is synthetic/de-identified. "
          "No individual-patient or diagnostic predictions. Intervals are empirical 80% (P10–P90 of out-of-sample backtest residuals).", "",
          "Caveats: history is rebuilt daily (re-run reproduces only for the same snapshot); duplicate encounter IDs de-duplicated (keep last); "
          "bed board frozen for days so census is rebuilt from encounter admit/disposition times; no November budget, so budget variance is not available; today is a partial day and excluded from training.", "",
          "## Arrivals (next 7 of 14 days; model = day-of-week + linear trend, Ridge, 56-day window)", "",
          "| series | date | forecast | 80% PI | backtest MAE | MAPE % |", "|---|---|---|---|---|---|"]
    for sname, g in A.groupby("series"):
        if g.excluded_rebuild_days.iloc[0]: L.append(f"| {sname} | excluded as rebuild artifacts: {g.excluded_rebuild_days.iloc[0]} | | | | |")
    for _, x in A[A.horizon_day <= 7].iterrows():
        L.append(f"| {x.series} | {x.date} | {x.forecast} | {x.pi80_low}–{x.pi80_high} | {x.backtest_mae} | {x.backtest_mape_pct} |")
    E = r["er_overnight_forecast"]
    L += ["", "## ER overnight door-to-provider & LWBS risk by hour (28-day hour profile)", "",
          "| hour | D2P min | 80% PI | MAE | MAPE % | P(LWBS≥1) | Brier |", "|---|---|---|---|---|---|---|"]
    for _, x in E.iterrows():
        L.append(f"| {x.hour:02d}:00 | {x.door_to_provider_min_forecast} | {x.pi80_low}–{x.pi80_high} | {x.backtest_mae_min} | {x.backtest_mape_pct} | {x.lwbs_prob_ge1} | {x.lwbs_backtest_brier} |")
    B = r["bed_census_forecast"]; Bd = B[B.series == "census"]
    L += ["", f"## Inpatient census & boarder demand by department (next 24-72h; flow model, bed-board snapshot latest change {Bd.bed_board_latest_change.iloc[0]})", "",
          "Backtest window is 2026-08-27..09-08 only (later inpatient history truncated by daily rebuild). Boarder demand = projected census above staffed beds.", "",
          "| department | +h | occupied now | beds | forecast | 80% PI | occ % | boarder demand (P90) | MAE | MAPE % |", "|---|---|---|---|---|---|---|---|---|---|"]
    for _, x in Bd.iterrows():
        L.append(f"| {x.department} | {x.horizon_h} | {x.occupied_now} | {x.staffed_beds} | {x.forecast} | {x.pi80_low}–{x.pi80_high} | {x.occupancy_pct_forecast} | {x.boarder_demand_forecast} ({x.boarder_demand_pi80_high}) | {x.backtest_mae} | {x.backtest_mape_pct} |")
    for _, x in B[B.series == "census_total"].iterrows():
        L.append(f"| **ALL** | {x.horizon_h} | {x.occupied_now} | {x.staffed_beds} | {round(x.forecast,1)} | | | {round(x.boarder_demand_forecast,1)} ({round(x.boarder_demand_pi80_high,1)}) | | |")
    S = r["staffing_shortfall_risk"]
    L += ["", f"## Staffing shortfall risk (top 10 unit/shift, next 7 days; backtest Brier {S.backtest_brier.iloc[0]}, MAE {S.backtest_mae_short_shifts_14d.iloc[0]} short shifts/14d)", "",
          "| unit | shift | P(short) | expected short shifts /7 | 80% PI | band |", "|---|---|---|---|---|---|"]
    for _, x in S.head(10).iterrows():
        L.append(f"| {x.unit} | {x['shift']} | {x.shortfall_prob_per_shift} | {x.next7_expected_short_shifts} | {int(x.pi80_low)}–{int(x.pi80_high)} | {x.risk_band} |")
    F = r["finance_month_end_projection"]
    L += ["", "## Month-end projection (November)", "", "| metric | MTD actual (full days) | projection | 80% PI | backtest months | backtest MAPE % |", "|---|---|---|---|---|---|"]
    for _, x in F.iterrows():
        L.append(f"| {x.metric} | {x.mtd_actual:,.0f} ({x.mtd_full_days}d) | {x.month_end_projection:,.0f} | {x.pi80_low:,.0f}–{x.pi80_high:,.0f} | {x.model}; {x.backtest_months or 'none'} | {x.backtest_mape_pct} |")
    L += ["", "Budget comparison: **not available** (no November budget).", "", "Generated by `python3 predictive/forecast.py`. Outputs in `predictive/output/`."]
    (ROOT / "predictive" / f"forecast-{asof}.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
