# sp500-outlook (orchestrator)

**What it does:** the entry point of the plugin. Typing `/sp500-outlook` (or `/sp500-outlook 2025-12-01`
for a past date) runs the seven skills in order - data, macro, ranking,
track-record, news (in parallel), report, verify - and publishes the
dashboard, Excel file and memo only if verification does not fail.

**Input:** one analysis date (default: latest close). **Output:** `runs/<date>/` with every file, plus the
published dashboard. **Typical run:** about 2-3 minutes with the backtest cached.
