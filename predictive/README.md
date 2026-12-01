# predictive/ — SYNTHETIC-DATA operational forecasts (decision support only)
No individual-patient or clinical predictions; aggregates only.

    python3 predictive/forecast.py --asof 2026-11-04   # -> predictive/output/*.csv + predictive/forecast-<asof>.md

| output | model | backtest |
|---|---|---|
| arrivals_forecast.csv (ER/Casualty/OPD, 14d) | Ridge: day-of-week dummies + linear trend; lookback 28/42/56d picked by backtest MAE | 4 rolling origins x 14d; MAE/MAPE; PI = P10/P90 of residuals |
| er_overnight_forecast.csv (22:00-06:00) | 28-day hour-of-day profile; LWBS = P(>=1 per hour) | 2 holdout weeks; MAE/MAPE minutes, Brier for LWBS |
| bed_census_forecast.csv (+24/48/72h by dept, boarder demand) | flow model from beds.csv occupied + admits/day & median LOS | stable window 2026-08-27..09-08 only |
| staffing_shortfall_risk.csv (unit x shift, next 7d) | 28-day empirical shortfall rate; binomial PI | 14-day holdout Brier + MAE |
| finance_month_end_projection.csv | MTD full days + daily model (trend vs no-trend chosen by month-end backtest) | Sep & Oct 2026 projected from same # of elapsed days |

Caveats handled: duplicate encounter IDs deduped; partial today excluded; trailing history-rebuild spikes dropped (robust z>6 vs prior 4 weeks);
inpatient history after mid-Sep truncated by rebuild (so census uses bed board + stable-window rates); no November budget -> "not available".
