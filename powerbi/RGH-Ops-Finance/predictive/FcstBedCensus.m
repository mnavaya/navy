// FcstBedCensus — SYNTHETIC-DATA FORECAST (operational decision support only; not clinical, not patient-level)
// Source: pDataRoot/predictive/output/bed_census_forecast.csv  (regenerate: python3 predictive/forecast.py)
let
    Source = Csv.Document(File.Contents(pDataRoot & "/predictive/output/bed_census_forecast.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promote = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promote, {
        {"series", type text},
        {"department", type text},
        {"horizon_h", Int64.Type},
        {"date", type date},
        {"occupied_now", Int64.Type},
        {"staffed_beds", Int64.Type},
        {"forecast", type number},
        {"pi80_low", type number},
        {"pi80_high", type number},
        {"occupancy_pct_forecast", type number},
        {"boarder_demand_forecast", Int64.Type},
        {"boarder_demand_pi80_high", type number},
        {"backtest_mae", type number},
        {"backtest_mape_pct", type number},
        {"backtest_n", type number},
        {"los_days_median", type number},
        {"admits_per_day", type number},
        {"bed_board_latest_change", type text},
        {"label", type text}
    }, "en-US")
in
    Typed
