---
name: macro-stress-gauge
description: Measures US macro stress for the sp500-future-perf workflow - yield-curve inversion, credit spreads and the real-time Sahm rule from FRED (live via the FRED MCP connector, history from the data repo) - and turns it into a stress score s between 0 and 1 and the factor weights the ranking will use. Use it as step 2 of /sp500-future-perf, or when the user asks about the current macro regime, recession signals or why the model's weights are what they are.
---

# macro-stress-gauge

Step 2 of `/sp500-future-perf`. Runs after market-data-prep (it needs `runs/<as_of>/data_manifest.json`).

## Inputs
- `runs/<as_of>/data_manifest.json` (as-of date, data commit, mode).
- FRED history from the same data commit (`fred_daily.csv`, `fred_monthly.csv`).
- FRED MCP connector (live check of the latest values).

## Steps

1. **Fetch the latest values live from the FRED MCP connector** (skip in historical mode).
   Call `fred-get-series-observations` four times, `sort_order=desc`, `limit=13`:
   - `T10Y3M`, `frequency_aggregation=m`, `aggregation_method=avg`
   - `BAA10Y`, `frequency_aggregation=m`, `aggregation_method=avg`
   - `SP500`, `frequency_aggregation=m`, `aggregation_method=avg`
   - `SAHMREALTIME` (monthly already, no aggregation)
   Save `runs/<as_of>/fred_mcp_latest.json` as
   `{"T10Y3M": {"observations": [...]}, "BAA10Y": {...}, "SP500": {...}, "SAHMREALTIME": {...}}`,
   copying each `observations` array exactly as returned (dates and values as strings, "." kept).

2. **Compute the stress score:**
   ```
   python <this skill's folder>/scripts/compute_stress.py --run runs/<as_of>
   ```
   The script compares the 12-13 latest monthly values of the GitHub history with the MCP values
   (tolerance 0.011 pp for rates, 0.2% for the index) and stops with `GATE FAILED` if they disagree
   or if a series is stale (daily series > 7 days, Sahm value > 70 days). If a gate fails, stop the
   workflow and report the reason.

3. **Report in 3 lines**, reading only `macro_stress.json`: the three signals with their input values,
   the stress score s, and the weights applied (normal vs stress).

## Method (explain if asked)
Each signal is 0 or 1 at date t, using only data published by t:
- **Curve:** 21-trading-day average of `T10Y3M` (10-year minus 3-month Treasury) < 0.
- **Credit:** 21-day average of `BAA10Y` (Baa corporate minus 10-year Treasury) above the mean + 1
  standard deviation of its previous 36 monthly averages.
- **Labor:** latest real-time Sahm rule value >= 0.5 (a monthly value counts as public 7 days after
  its month ends; the real-time series is not revised, so no look-ahead).

s = average of the three signals (0, 1/3, 2/3, 1).
Weights = (1 - s) x normal + s x stress (pre-registered in `lib/sp500fp/weights.py`):
value 25->20%, quality 30->40%, growth 15->10%, momentum 15->5%, low volatility 10->20%, trend 5%.
Rationale: quality and low volatility protect in downturns; momentum crashes at turning points.

## Outputs (`runs/<as_of>/`)
`macro_stress.json` (today), `macro_stress_history.csv` (every month-end since Jan 2014, used by
ranking-backtest), `macro_series.csv` (monthly averages incl. the S&P 500 index, used by
results-verifier for the SPY cross-check).
