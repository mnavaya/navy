# Market intelligence (PUBLIC / MARKET data)
External public items only, labelled `data_class=PUBLIC_MARKET`; never mixed with internal synthetic data.
- `python3 market_intel/market_intel.py --date YYYY-MM-DD [--no-live]`
- Live: Federal Register API (CMS + FDA rules/proposed rules, last `lookback_days`), openFDA drug shortages (non-reverified updates).
- Curated: `curated/YYYY-MM-DD.json` items gathered from web search/fetch; each must have `source_url` + `area` or it is rejected.
- Outputs: `digest-YYYY-MM-DD.md`, `market_intel-YYYY-MM-DD.json`, cumulative `market_intel.csv` (Power BI `FactMarketIntel`).
- Owner TODO: fill `config.json` market.region/state/metro_cbsa/counties and `competitors`.
