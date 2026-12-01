# Predictive layer (SYNTHETIC-DATA FORECASTS)

Operational decision support only. No individual-patient or clinical predictions, no diagnosis.

1. `python3 predictive/forecast.py --asof YYYY-MM-DD` writes `predictive/output/*.csv`.
2. In Power BI, add each `Fcst*.m` here as a Blank query (uses existing `pDataRoot`), name it as the file stem.
3. Paste `FORECAST-MEASURES.dax` measures.
4. Suggested visuals: line chart of actual vs `forecast` with `pi80_low`/`pi80_high` as error bands; card showing `backtest_mape_pct`.
   Always show the backtest accuracy and the "synthetic data forecast" label next to a forecast.

RLS: apply existing roles (see `../rls-roles.md`): finance projection → cfo/analyst; arrivals/ER/beds/staffing → ops_manager/analyst (cfo summary only).
