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

2. **Report in 4-5 lines** from `backtest_summary.json`, variant A first: hit rate vs base rate
   (lift and its Newey-West t-stat), top-minus-bottom spread, top decile vs SPY and vs RSP, mean IC,
   and how many years the spread was positive. Then one line comparing the ablations (B, C, D vs A).

3. **Be honest about what the numbers mean.** If lift, spread or IC are negative or not significant
   (|t| < 2), say plainly that the backtest does not show a reliable edge over the period, and list
   the caveats below. Never present the model as predictive when the backtest does not support it.
   Never change weights after seeing results (the weights are pre-registered).

## Method (explain if asked)
- Formation dates: last trading day of each month, Jan 2015 -> the last date with 252 trading days
  of future prices (132 dates in the Dec 2026 run).
- At each date: universe = current S&P 500 members **already in the index at that date**
  (`date_added <= t`), with 12 months of prices. Factors, sector z-scores and weights are rebuilt
  with data known at t (same code as stock-factor-ranking; the script checks that no SEC figure is
  used before its availability date).
- Forward return = total return from the close at t to the close 252 trading days later;
  excess = stock return - SPY return.
- Metrics per date: base rate (share of stocks beating SPY), hit rate of the top decile, lift = hit -
  base rate, bottom-decile hit (share lagging SPY), equal-weighted top and bottom decile returns,
  spread = top - bottom, top vs SPY and vs RSP (equal-weight S&P 500), rank IC (Spearman of score vs
  excess return).
- Windows overlap month to month, so t-stats use Newey-West (11 lags); the yearly table uses only
  December formations (non-overlapping).
- Ablations: A full model, B fundamentals only, C technical only, D full model without the macro overlay.
- Diagnostic: single-factor rank ICs (`backtest_factor_ic.csv`), reported but never used to set weights.

## Caveats to always mention
- Residual survivorship bias: companies removed from the index since then are missing. They were
  often volatile, low-quality names, so this flatters the bottom decile and works against the model.
- Equal-weighted deciles vs a cap-weighted SPY: compare with RSP to separate the size effect.
- 2015-2025 was dominated by mega-cap growth and high-beta rallies, a hard regime for value and
  low-volatility factors.
