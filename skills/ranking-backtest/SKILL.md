---
name: ranking-backtest
description: Walk-forward test of the sp500-future-perf ranking model on every month-end since January 2015 - rebuilds the exact same model with data known at each date, measures each stock's next-12-month total return versus SPY, and reports hit rate, lift versus the base rate, top-minus-bottom spread, rank IC, excess return versus SPY and RSP, a year-by-year table and four pre-registered ablations. Use it as step 4 of /sp500-future-perf, or when the user asks whether the model worked in the past, how reliable the ranking is, or what each building block adds.
---

# ranking-backtest

Step 4 of `/sp500-future-perf`. Needs market-data-prep and macro-stress-gauge outputs in
`runs/<as_of>/` (it reads `macro_stress_history.csv`). Never round, rephrase or invent a backtest
figure: quote the files.

## Steps

1. **Run (or load from cache):**
   ```
   python <this skill's folder>/scripts/run_backtest.py --run runs/<as_of>
   ```
   The result is cached under `cache/backtest/<key>/`; the key changes when the data commit or the
   model code changes, so a cached result always matches the current model and data. `--force`
   recomputes (about 25 seconds). A `GATE FAILED` (fewer than 100 formation dates, or a SEC figure
   used before its availability date) stops the workflow: report it. If the backtest cannot run, the
   workflow continues and the deliverables must say "backtest unavailable".

2. **Report in 4-5 lines** from `backtest_summary.json`, variant A first: mean rank IC and its
   Newey-West t, top-minus-bottom spread (t), top decile vs RSP and vs SPY, hit rate vs base rate
   (vs RSP and vs SPY), and how many years the spread was positive. Then one line on the ablations
   (B, C, D vs A), one on the 1/3/12-month horizons, and the universe used (`universe_mode`,
   `removed_names_coverage`).

3. **Be honest about what the numbers mean.** If lift, spread or IC are negative or not significant
   (|t| < 2), say plainly that the backtest does not show a reliable edge over the period, and list
   the caveats below. Never present the model as predictive when the backtest does not support it.
   Never change weights after seeing results (block weights pre-registered in v1.0; v1.1 changes are
   logged in docs/decision-log-v1.1.md with the rule written before the rerun).

## Method (explain if asked)
- Formation dates: last trading day of each month, Jan 2015 -> the last date with 252 trading days
  of future prices (132 dates in the Dec 2026 run).
- At each date: universe = **S&P 500 members at that date**, rebuilt by undoing the Wikipedia change
  log (Historical components page) from today's list; removed companies are included when Yahoo still
  has their prices and SEC their filings, and they pass a ticker-reuse guard (prices and filings in
  the year before removal). Fallback if the change log is missing: current members with
  `date_added <= t`. 12 months of prices required. Factors, peer-group z-scores and weights are rebuilt
  with data known at t (same code as stock-factor-ranking; the script checks that no SEC figure is
  used before its availability date).
- Forward return = total return from the close at t to the close 252 trading days later; a stock
  that stops trading keeps its last price (cash proceeds); excess = stock return - SPY (or RSP).
- Metrics per date: base rate (share of stocks beating SPY), hit rate of the top decile, lift = hit -
  base rate, bottom-decile hit (share lagging SPY), equal-weighted top and bottom decile returns,
  spread = top - bottom, top vs SPY and vs RSP (equal-weight S&P 500), rank IC (Spearman of score vs
  excess return).
- Windows overlap month to month, so t-stats use Newey-West (11 lags); the yearly table uses only
  December formations (non-overlapping).
- Ablations: A model as used today (macro context only), B fundamentals only, C technical only,
  D = A with the macro overlay switched on (the evidence for rule D29: macro stays out of the score
  unless it adds >= 1 pt/yr of spread and >= 0.01 of IC).
- Horizons (diagnostic, variant A, vs RSP): rank IC and spread at 1, 3 and 12 months, Newey-West
  lags 0, 2 and 11 (`backtest_horizons.csv`).
- Diagnostic: single-factor rank ICs (`backtest_factor_ic.csv`), reported but never used to set weights.

## Caveats to always mention
- Residual survivorship bias: about a third of the companies removed since 2015 are included; the
  others (mostly acquired or bankrupt, delisted from Yahoo) are missing, and a delisting keeps its last
  price, so failures are understated. v1.0 used current members only, which made the spread look
  much worse (see docs/results/).
- Current GICS sectors are applied to past dates; removed companies get a sector from their SEC SIC code.
- Equal-weighted deciles vs a cap-weighted SPY: compare with RSP to separate the size effect.
- 2015-2025 was dominated by mega-cap growth and high-beta rallies, a hard regime for value and
  low-volatility factors.
