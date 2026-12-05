# sp500-future-perf (orchestrator)

**What it does:** the entry point of the plugin. Typing `/sp500-future-perf` (or `/sp500-future-perf 2025-12-01`
for a past date) runs the seven skills in order - market-data-prep, macro-stress-gauge, stock-factor-ranking,
ranking-backtest, sector-news-brief (in parallel), pm-deliverables, results-verifier - and publishes the
dashboard, Excel file and memo only if verification does not fail.

**Input:** one analysis date (default: latest close). **Output:** `runs/<date>/` with every file, plus the
published dashboard. **Typical run:** about 2-3 minutes with the backtest cached.
