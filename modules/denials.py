"""Denial-risk scoring from aggregated finance data (interpretable logistic regression) + CMS price-transparency checklist.

Data note: finance/revenue_daily.csv has no claim-level rows. The unit of analysis is a daily
cost-center x payer x source batch; label = batch denial rate (denials/gross_charges) in the top quartile
of the training window. Scores are operational work-queue priorities, not claim adjudication predictions.
"""
from __future__ import annotations
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from ._data import load

CAT = ["payer_class", "source", "cost_center_id"]

def _frame():
    r = load("finance/revenue_daily.csv")
    r = r[(r.is_partial_day == 0) & (r.gross_charges > 0)].copy()
    r["date"] = pd.to_datetime(r.date); r["denial_rate"] = r.denials / r.gross_charges
    r["dow"] = r.date.dt.dayofweek.astype(str); r["log_enc"] = np.log1p(r.encounter_count)
    return r.sort_values("date")

def _X(df, cols=None):
    X = pd.get_dummies(df[CAT + ["dow"]].astype(str), prefix_sep="=").astype(float); X["log_encounters"] = df.log_enc.values
    return X.reindex(columns=cols, fill_value=0.0) if cols is not None else X

def train_and_backtest(train_frac: float = 0.7) -> dict:
    r = _frame(); dates = np.sort(r.date.unique()); cut = dates[int(len(dates) * train_frac)]
    tr, te = r[r.date < cut], r[r.date >= cut]; thr = tr.denial_rate.quantile(.75)
    Xtr = _X(tr); m = LogisticRegression(C=1.0, max_iter=2000).fit(Xtr, tr.denial_rate >= thr)
    p = m.predict_proba(_X(te, Xtr.columns))[:, 1]; yte = te.denial_rate >= thr
    auc = roc_auc_score(yte, p) if yte.nunique() > 1 else float("nan")
    coef = pd.DataFrame({"feature": Xtr.columns, "coef": m.coef_[0], "odds_ratio": np.exp(m.coef_[0])}).sort_values("coef", ascending=False).round(3)
    return {"model": m, "columns": list(Xtr.columns), "threshold_denial_rate": float(thr), "cutoff_date": str(pd.Timestamp(cut).date()),
            "n_train": len(tr), "n_test": len(te), "backtest_auc": round(float(auc), 3), "coefficients": coef.reset_index(drop=True)}

def score(fit: dict | None = None) -> pd.DataFrame:
    fit = fit or train_and_backtest(); r = _frame()
    r["risk_score"] = (100 * fit["model"].predict_proba(_X(r, fit["columns"]))[:, 1]).round(1); return r

def risk_by(dim: str = "payer_class", fit: dict | None = None) -> pd.DataFrame:
    s = score(fit)
    g = s.groupby(dim).agg(gross=("gross_charges", "sum"), denials=("denials", "sum"), mean_risk=("risk_score", "mean")).reset_index()
    g["denial_rate_pct"] = (100 * g.denials / g.gross).round(2); return g.sort_values("mean_risk", ascending=False).round(1)

PRICE_TRANSPARENCY_SOURCE = "https://www.cms.gov/priorities/key-initiatives/hospital-price-transparency/hospitals"
PRICE_TRANSPARENCY_CHECKLIST = [
    {"id": "PT1", "requirement": "Standard charges posted prominently on a publicly available website", "cfr": "45 CFR 180.40"},
    {"id": "PT2", "requirement": "Single machine-readable file with gross charges for all items and services", "cfr": "45 CFR 180.50"},
    {"id": "PT3", "requirement": "MRF includes discounted cash prices", "cfr": "45 CFR 180.50"},
    {"id": "PT4", "requirement": "MRF includes payer-specific negotiated charges", "cfr": "45 CFR 180.50"},
    {"id": "PT5", "requirement": "MRF includes de-identified minimum and maximum negotiated charges", "cfr": "45 CFR 180.50"},
    {"id": "PT6", "requirement": "Consumer-friendly display of at least 300 shoppable services (or all if fewer), plain-language, grouped with ancillaries", "cfr": "45 CFR 180.60"},
    {"id": "PT7", "requirement": "Shoppable display includes cash price, payer-specific, de-identified min/max (or compliant price estimator tool)", "cfr": "45 CFR 180.60"},
    {"id": "PT8", "requirement": "Process to respond to CMS warning notice / corrective action plan (enforcement, possible civil monetary penalty)", "cfr": "45 CFR 180 Subparts C-D"},
]

def price_transparency_checklist(status: dict | None = None) -> pd.DataFrame:
    """status: optional {id: 'met'|'not_met'|'unknown'}. Defaults to 'unknown' — this project has no MRF to audit."""
    df = pd.DataFrame(PRICE_TRANSPARENCY_CHECKLIST); df["status"] = df.id.map(status or {}).fillna("unknown"); df["source"] = PRICE_TRANSPARENCY_SOURCE; return df
