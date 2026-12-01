// FcstStaffingRisk — SYNTHETIC-DATA FORECAST (operational decision support only; not clinical, not patient-level)
// Source: pDataRoot/predictive/output/staffing_shortfall_risk.csv  (regenerate: python3 predictive/forecast.py)
let
    Source = Csv.Document(File.Contents(pDataRoot & "/predictive/output/staffing_shortfall_risk.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promote = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promote, {
        {"unit", type text},
        {"shift", type text},
        {"shortfall_prob_per_shift", type number},
        {"shifts_in_28d", Int64.Type},
        {"avg_sick_calls", type number},
        {"avg_ot_hours", type number},
        {"next7_expected_short_shifts", type number},
        {"pi80_low", type number},
        {"pi80_high", type number},
        {"risk_band", type text},
        {"backtest_brier", type number},
        {"backtest_mae_short_shifts_14d", type number},
        {"backtest_mape_pct", type number},
        {"forecast_window", type text},
        {"label", type text}
    }, "en-US")
in
    Typed
