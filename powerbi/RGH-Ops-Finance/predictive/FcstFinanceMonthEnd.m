// FcstFinanceMonthEnd — SYNTHETIC-DATA FORECAST (operational decision support only; not clinical, not patient-level)
// Source: pDataRoot/predictive/output/finance_month_end_projection.csv  (regenerate: python3 predictive/forecast.py)
let
    Source = Csv.Document(File.Contents(pDataRoot & "/predictive/output/finance_month_end_projection.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promote = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promote, {
        {"metric", type text},
        {"month", type text},
        {"model", type text},
        {"mtd_full_days", Int64.Type},
        {"mtd_actual", type number},
        {"days_projected", Int64.Type},
        {"month_end_projection", type number},
        {"pi80_low", type number},
        {"pi80_high", type number},
        {"backtest_months", type text},
        {"backtest_mae", type number},
        {"backtest_mape_pct", type number},
        {"daily_backtest_mape_pct", type number},
        {"budget_comparison", type text},
        {"label", type text}
    }, "en-US")
in
    Typed
