// FcstArrivals — SYNTHETIC-DATA FORECAST (operational decision support only; not clinical, not patient-level)
// Source: pDataRoot/predictive/output/arrivals_forecast.csv  (regenerate: python3 predictive/forecast.py)
let
    Source = Csv.Document(File.Contents(pDataRoot & "/predictive/output/arrivals_forecast.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promote = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promote, {
        {"series", type text},
        {"date", type date},
        {"lookback_days", Int64.Type},
        {"horizon_day", Int64.Type},
        {"forecast", type number},
        {"pi80_low", type number},
        {"pi80_high", type number},
        {"backtest_bias", type number},
        {"backtest_mae", type number},
        {"backtest_mape_pct", type number},
        {"backtest_n", Int64.Type},
        {"last_actual_date", type text},
        {"excluded_rebuild_days", type text},
        {"label", type text}
    }, "en-US")
in
    Typed
