// FcstErOvernight — SYNTHETIC-DATA FORECAST (operational decision support only; not clinical, not patient-level)
// Source: pDataRoot/predictive/output/er_overnight_forecast.csv  (regenerate: python3 predictive/forecast.py)
let
    Source = Csv.Document(File.Contents(pDataRoot & "/predictive/output/er_overnight_forecast.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promote = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promote, {
        {"series", type text},
        {"hour", Int64.Type},
        {"next_night", type text},
        {"door_to_provider_min_forecast", type number},
        {"pi80_low", type number},
        {"pi80_high", type number},
        {"backtest_mae_min", type number},
        {"backtest_mape_pct", type number},
        {"lwbs_prob_ge1", type number},
        {"lwbs_expected_count", type number},
        {"lwbs_backtest_brier", type number},
        {"lwbs_backtest_mae_count", type number},
        {"backtest_n", Int64.Type},
        {"label", type text}
    }, "en-US")
in
    Typed
